"""Execução autenticada de compras previamente autorizadas."""

from typing import Annotated

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field

from buyer.core.auth import bearer_scheme
from payments.authorization import AuthorizationError
from payments.checkout import CheckoutError
from seller.access import require_principal
from seller.orders import OrderError, Principal
from seller.repository import RepositoryUnavailable

router = APIRouter(tags=["Payment execution"])


class ExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authorization_id: str = Field(min_length=1, max_length=200)


def get_execution_service(request: Request):
    service = getattr(
        request.app.state, "payment_execution_service", None
    )
    if service is None:
        raise HTTPException(503, "Payment execution unavailable.")
    return service


@router.post("/orders/{order_id}/execute")
async def execute_payment(
    order_id: str,
    payload: ExecutionRequest,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_execution_service)],
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
):
    try:
        return await service.execute(
            principal,
            order_id,
            payload.authorization_id,
            access_token=(
                credentials.credentials if credentials else None
            ),
        )
    except (AuthorizationError, CheckoutError, OrderError) as error:
        raise HTTPException(
            error.status_code, str(error)
        ) from None
    except (RepositoryUnavailable, BotoCoreError, ClientError):
        raise HTTPException(
            503,
            "Payment outcome unavailable. Consult the existing order.",
        ) from None
