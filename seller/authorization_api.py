"""Authenticated financial authorization endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from payments.authorization import AuthorizationError
from seller.access import require_principal
from seller.orders import OrderError, Principal
from seller.repository import RepositoryUnavailable


router = APIRouter(tags=["Financial authorization"])


def get_authorization_service(request: Request):
    service = getattr(
        request.app.state, "authorization_service", None
    )

    if service is None:
        raise HTTPException(503, "Authorization unavailable.")

    return service


def execute(operation, *args):
    try:
        result = operation(*args)
    except (AuthorizationError, OrderError) as error:
        raise HTTPException(
            error.status_code, str(error)
        ) from None
    except RepositoryUnavailable:
        raise HTTPException(
            503, "Financial storage unavailable."
        ) from None

    return JSONResponse(
        content=result,
        headers={"Cache-Control": "no-store"},
    )


@router.post("/financial/budget/configure")
def configure_budget(
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_authorization_service)],
):
    return execute(service.configure, principal)


@router.get("/financial/budget")
def get_budget(
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_authorization_service)],
):
    return execute(service.budget, principal)


@router.post("/orders/{order_id}/authorization")
def authorize_order(
    order_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_authorization_service)],
):
    return execute(service.issue, principal, order_id)


@router.post("/authorizations/{authorization_id}/approve")
def approve_authorization(
    authorization_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_authorization_service)],
):
    return execute(service.approve, principal, authorization_id)


@router.post("/authorizations/{authorization_id}/revoke")
def revoke_authorization(
    authorization_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    service: Annotated[object, Depends(get_authorization_service)],
):
    return execute(service.revoke, principal, authorization_id)
