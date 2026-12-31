"""Checkout HTTP x402 vinculado a pedido e tentativa persistentes."""

import base64
from datetime import UTC, datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from x402.schemas import PaymentPayload, PaymentRequired, PaymentRequirements

from payments.authorization import AuthorizationError
from payments.checkout import CheckoutError
from payments.x402_gateway import X402Gateway
from seller.access import require_principal
from seller.orders import OrderError, Principal
from seller.repository import RepositoryUnavailable

router = APIRouter(tags=["Checkout"])
CACHE_HEADERS = {"Cache-Control": "no-store"}
DOMAIN_ERRORS = (AuthorizationError, CheckoutError, OrderError)


def get_checkout_service(request: Request):
    service = getattr(request.app.state, "payment_checkout_service", None)
    if service is None:
        raise HTTPException(
            503, "Integração autenticada de checkout ainda não configurada."
        )
    return service


def get_x402_gateway(request: Request):
    gateway = getattr(request.app.state, "x402_gateway", None)
    if gateway is None:
        gateway = X402Gateway()
        request.app.state.x402_gateway = gateway
    return gateway


def requirements_for(checkout):
    terms = checkout["payment"]["payment_terms"]
    return PaymentRequirements(
        scheme="exact",
        network=terms["network"],
        asset=terms["asset"],
        amount=terms["amount_units"],
        pay_to=terms["recipient"],
        max_timeout_seconds=300,
        extra={"name": "USDC", "version": "2"},
    )


def pending_response(checkout, settlement=None):
    headers = dict(CACHE_HEADERS)
    if settlement is not None:
        headers["PAYMENT-RESPONSE"] = base64.b64encode(
            settlement.model_dump_json(
                by_alias=True, exclude_none=True
            ).encode()
        ).decode()

    return JSONResponse(
        status_code=200 if checkout["phase"] == "confirmed" else 202,
        headers=headers,
        content={
            "payment": checkout["payment"],
            "phase": checkout["phase"],
            "requires_reconciliation": checkout["phase"] in {
                "submitting", "submitted"
            },
        },
    )


def decode_payment(header):
    try:
        raw = base64.b64decode(header, validate=True)
        payload = PaymentPayload.model_validate_json(raw)
    except (ValueError, TypeError):
        raise HTTPException(400, "Autorização x402 inválida.") from None

    if payload.x402_version != 2:
        raise HTTPException(400, "Somente x402 v2 é aceito.")
    return payload


def matches_transfer(payload, expected):
    incoming = payload.payload.get("authorization")
    if not isinstance(incoming, dict):
        return False

    def same_address(value, address):
        return isinstance(value, str) and value.lower() == address.lower()

    nonce = incoming.get("nonce")
    return (
        same_address(incoming.get("from"), expected["payer"])
        and same_address(incoming.get("to"), expected["recipient"])
        and str(incoming.get("value")) == expected["amount_units"]
        and isinstance(nonce, str)
        and nonce.lower() == expected["nonce"].lower()
        and str(incoming.get("validAfter")) == str(expected["valid_after"])
        and str(incoming.get("validBefore")) == str(expected["valid_before"])
    )


async def process_checkout(
    principal, order_id, authorization_id, payment_header, service, gateway
):
    checkout = await run_in_threadpool(
        service.prepare, principal, order_id, authorization_id
    )

    if checkout["phase"] in {"submitting", "submitted", "confirmed"}:
        return pending_response(checkout)

    requirements = requirements_for(checkout)

    if payment_header is None:
        if checkout["phase"] != "prepared":
            return pending_response(checkout)

        authorization = await run_in_threadpool(
            service.authorizations.validate, principal, authorization_id
        )
        expires_at = datetime.fromisoformat(
            authorization["expires_at"].replace("Z", "+00:00")
        )
        if (expires_at - datetime.now(UTC)).total_seconds() < 305:
            raise HTTPException(
                409, "Autorização próxima do vencimento; requer nova validação."
            )

        required = PaymentRequired(accepts=[requirements])
        body = required.model_dump(
            mode="json", by_alias=True, exclude_none=True
        )
        encoded = base64.b64encode(
            required.model_dump_json(
                by_alias=True, exclude_none=True
            ).encode()
        ).decode()

        return JSONResponse(
            status_code=402,
            content=body,
            headers={**CACHE_HEADERS, "PAYMENT-REQUIRED": encoded},
        )

    payload = decode_payment(payment_header)

    if payload.accepted.model_dump(
        mode="json", by_alias=True, exclude_none=True
    ) != requirements.model_dump(
        mode="json", by_alias=True, exclude_none=True
    ):
        raise HTTPException(403, "Condições diferentes das contratadas.")

    checkout = await run_in_threadpool(
        service.mark_claimed, principal, order_id
    )
    expected = checkout["transfer_authorization"]

    if not matches_transfer(payload, expected):
        raise HTTPException(403, "Transferência não vinculada ao pedido.")

    try:
        verified = await gateway.verify(payload, requirements)
    except (httpx.HTTPError, ValueError, RuntimeError):
        raise HTTPException(
            503, "Verificação indisponível; consulte o pagamento existente."
        ) from None

    if verified is not True:
        raise HTTPException(403, "Pagamento não verificado pelo facilitador.")

    checkout, acquired = await run_in_threadpool(
        service.begin_submission, principal, order_id, expected["nonce"]
    )
    if not acquired:
        return pending_response(checkout)

    # Após adquirir o envio, qualquer incerteza permanece pendente.
    try:
        settlement = await gateway.settle(payload, requirements)
    except (httpx.HTTPError, ValueError, RuntimeError):
        return pending_response(checkout)

    if (
        settlement.success is not True
        or settlement.network != requirements.network
    ):
        return pending_response(checkout)

    try:
        checkout = await run_in_threadpool(
            service.record_transaction,
            principal,
            order_id,
            settlement.transaction,
        )
    except (RepositoryUnavailable, CheckoutError):
        return JSONResponse(
            status_code=202,
            headers=CACHE_HEADERS,
            content={
                "payment": checkout["payment"],
                "phase": checkout["phase"],
                "requires_reconciliation": True,
                "observed_transaction_hash": settlement.transaction,
            },
        )

    # A verificação independente na rede será feita antes da entrega.
    return pending_response(checkout, settlement)


@router.get("/orders/{order_id}/checkout")
async def checkout_order(
    order_id: str,
    authorization_id: Annotated[str, Query(min_length=1, max_length=200)],
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_checkout_service)],
    gateway: Annotated[object, Depends(get_x402_gateway)],
    payment_header: Annotated[
        str | None,
        Header(alias="PAYMENT-SIGNATURE", max_length=16384),
    ] = None,
):
    try:
        return await process_checkout(
            principal, order_id, authorization_id,
            payment_header, service, gateway,
        )
    except DOMAIN_ERRORS as error:
        raise HTTPException(error.status_code, str(error)) from None


@router.get("/orders/{order_id}/payment")
async def get_payment(
    order_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_checkout_service)],
):
    try:
        checkout = await run_in_threadpool(
            service.get, principal, order_id
        )
        return JSONResponse(
            content={
                "payment": checkout["payment"],
                "phase": checkout["phase"],
            },
            headers=CACHE_HEADERS,
        )
    except DOMAIN_ERRORS as error:
        raise HTTPException(error.status_code, str(error)) from None
