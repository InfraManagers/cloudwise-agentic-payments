"""Entrada privada da Lambda de assinatura, sem endpoint HTTP público."""

import logging
from functools import lru_cache

from fastapi import HTTPException

from payments.authorization import AuthorizationError
from payments.checkout import CheckoutError
from payments.signing_runtime import validate_request
from seller.orders import OrderError

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_runtime():
    from payments.signing_bootstrap import build_runtime

    return build_runtime()


def failure(status_code, reason):
    return {
        "ok": False,
        "error": {
            "status_code": status_code,
            "reason": reason,
        },
    }


def handler(event, context):
    try:
        validate_request(event)
        result = get_runtime().sign(event)
        return {"ok": True, "result": result}

    except HTTPException as error:
        status = error.status_code
        if status not in {401, 403, 404, 503}:
            status = 503
        return failure(status, "identity_validation_failed")

    except (AuthorizationError, CheckoutError, OrderError) as error:
        return failure(
            error.status_code,
            getattr(error, "reason", "signing_request_rejected"),
        )

    except Exception as error:
        # Não registrar evento, token, assinatura ou conteúdo da exceção.
        logger.error(
            "Signing runtime unavailable (%s).",
            type(error).__name__,
        )
        return failure(
            503, "signing_outcome_unknown_consult_existing_payment"
        )
