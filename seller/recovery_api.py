"""Confirmação e recuperação de entregas com identidade autenticada."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from requests.exceptions import RequestException
from starlette.concurrency import run_in_threadpool
from web3.exceptions import Web3Exception

from payments.authorization import AuthorizationError
from payments.checkout import CheckoutError
from seller.access import require_principal
from seller.orders import OrderError, Principal
from seller.repository import RepositoryUnavailable

router = APIRouter(tags=["Entrega e recuperação"])
CACHE_HEADERS = {"Cache-Control": "no-store"}


def get_fulfillment_service(request: Request):
    service = getattr(request.app.state, "fulfillment_service", None)
    if service is None:
        raise HTTPException(
            503, "Serviço autenticado de entrega ainda não configurado."
        )
    return service


async def execute(operation, principal, order_id):
    try:
        return await run_in_threadpool(
            operation, principal, order_id
        )
    except (CheckoutError, OrderError, AuthorizationError) as error:
        raise HTTPException(
            error.status_code, str(error)
        ) from None
    except (RepositoryUnavailable, RequestException, Web3Exception):
        raise HTTPException(
            503,
            "Consulta ou confirmação indisponível. "
            "Consulte o mesmo pedido novamente.",
        ) from None


@router.post("/orders/{order_id}/confirm")
async def confirm_order(
    order_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_fulfillment_service)],
):
    result = await execute(service.confirm, principal, order_id)
    return JSONResponse(content=result, headers=CACHE_HEADERS)


@router.get("/orders/{order_id}/result")
async def get_result(
    order_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_fulfillment_service)],
):
    result = await execute(service.get_result, principal, order_id)
    return JSONResponse(content=result, headers=CACHE_HEADERS)


@router.get("/orders/{order_id}/plan")
async def get_plan(
    order_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_fulfillment_service)],
):
    result = await execute(service.get_result, principal, order_id)
    return JSONResponse(
        content=result["delivery"], headers=CACHE_HEADERS
    )


@router.get("/orders/{order_id}/receipt")
async def get_receipt(
    order_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_fulfillment_service)],
):
    result = await execute(service.get_result, principal, order_id)
    return JSONResponse(
        content=result["receipt"], headers=CACHE_HEADERS
    )


@router.get("/orders/{order_id}/audit")
async def get_audit(
    order_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_fulfillment_service)],
):
    result = await execute(service.get_result, principal, order_id)
    return JSONResponse(
        content={
            "order_id": result["order"]["order_id"],
            "payment_id": result["payment"]["payment_id"],
            "authorization_id": result["receipt"]["authorization_id"],
            "transaction_hash": result["payment"]["transaction_hash"],
            "verification": result["verification"],
            "events": result["audit"],
        },
        headers=CACHE_HEADERS,
    )
