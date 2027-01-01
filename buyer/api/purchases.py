"""Authenticated purchase orchestration endpoints."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict

from buyer.adapters.payment_client import (
    PaymentClient,
    PaymentRejectedError,
    PaymentUnavailableError,
)
from buyer.api.company import require_principal
from buyer.api.tasks import get_task_service
from buyer.core.auth import bearer_scheme, unauthorized
from buyer.core.config import Settings, get_settings
from buyer.models.contracts import ContractValidationError, validate_contract
from buyer.models.identity import Principal
from buyer.repositories.tasks import TaskUnavailableError
from buyer.services.order_intent import (
    OrderIntentService,
    PurchaseNotAllowedError,
)
from buyer.services.plan_usage import simulate_plan
from buyer.services.purchase import PurchaseService
from buyer.services.tasks import TaskNotFoundError, TaskService

router = APIRouter(prefix="/tasks", tags=["Purchases"])


class OrderReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: UUID


class PaymentReference(OrderReference):
    authorization_id: UUID


def get_payment_client(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PaymentClient:
    if credentials is None:
        raise unauthorized()

    return PaymentClient(
        base_url=str(settings.seller_api_url),
        token=credentials.credentials,
    )


PrincipalDep = Annotated[Principal, Depends(require_principal)]
TasksDep = Annotated[TaskService, Depends(get_task_service)]
PaymentsDep = Annotated[PaymentClient, Depends(get_payment_client)]


def translate_error(error: Exception) -> HTTPException:
    if isinstance(error, TaskNotFoundError):
        return HTTPException(404, "Task not found.")
    if isinstance(error, PurchaseNotAllowedError):
        return HTTPException(403, "Purchase not allowed.")
    if isinstance(error, PaymentRejectedError):
        return HTTPException(
            error.status_code,
            "Financial operation rejected.",
        )

    return HTTPException(
        503,
        "Financial outcome unavailable. Consult the existing order.",
    )


DOMAIN_ERRORS = (
    TaskNotFoundError,
    TaskUnavailableError,
    PurchaseNotAllowedError,
    PaymentRejectedError,
    PaymentUnavailableError,
    ContractValidationError,
)


def verify_order(
    principal: Principal,
    task_id: str,
    order_id: str,
    tasks: TaskService,
    payments: PaymentClient,
) -> dict[str, Any]:
    tasks.get(principal, task_id)

    order = payments.get_order(order_id)
    validate_contract("Order", order)

    if (
        order["order_id"] != order_id
        or order["task_id"] != task_id
        or order["company_id"] != principal.company_id
        or order["user_id"] != principal.user_id
    ):
        raise TaskNotFoundError("Order not found.")

    return order


@router.post("/{task_id}/purchase/prepare")
def prepare_purchase(
    task_id: str,
    principal: PrincipalDep,
    tasks: TasksDep,
    payments: PaymentsDep,
) -> dict[str, Any]:
    try:
        service = PurchaseService(
            OrderIntentService(tasks),
            payments,
        )
        return service.prepare(principal, task_id)
    except DOMAIN_ERRORS as error:
        raise translate_error(error) from error


@router.post("/{task_id}/purchase/execute")
def execute_purchase(
    task_id: str,
    payload: PaymentReference,
    principal: PrincipalDep,
    tasks: TasksDep,
    payments: PaymentsDep,
) -> dict[str, Any]:
    try:
        verify_order(
            principal,
            task_id,
            str(payload.order_id),
            tasks,
            payments,
        )

        return payments.execute(
            str(payload.order_id),
            str(payload.authorization_id),
        )
    except DOMAIN_ERRORS as error:
        raise translate_error(error) from error


@router.get("/{task_id}/purchase/{order_id}/status")
def purchase_status(
    task_id: str,
    order_id: UUID,
    principal: PrincipalDep,
    tasks: TasksDep,
    payments: PaymentsDep,
) -> dict[str, Any]:
    try:
        verify_order(
            principal,
            task_id,
            str(order_id),
            tasks,
            payments,
        )
        return payments.get_payment(str(order_id))
    except DOMAIN_ERRORS as error:
        raise translate_error(error) from error


@router.post("/{task_id}/purchase/confirm")
def confirm_purchase(
    task_id: str,
    payload: OrderReference,
    principal: PrincipalDep,
    tasks: TasksDep,
    payments: PaymentsDep,
) -> dict[str, Any]:
    try:
        verify_order(
            principal,
            task_id,
            str(payload.order_id),
            tasks,
            payments,
        )
        return payments.confirm(str(payload.order_id))
    except DOMAIN_ERRORS as error:
        raise translate_error(error) from error


@router.get("/{task_id}/purchase/{order_id}/result")
def purchase_result(
    task_id: str,
    order_id: UUID,
    principal: PrincipalDep,
    tasks: TasksDep,
    payments: PaymentsDep,
) -> dict[str, Any]:
    try:
        verify_order(
            principal,
            task_id,
            str(order_id),
            tasks,
            payments,
        )
        result = payments.get_result(str(order_id))

        for name, contract in (
            ("order", "Order"),
            ("payment", "Payment"),
            ("delivery", "Delivery"),
            ("receipt", "Receipt"),
        ):
            if name not in result:
                raise PaymentUnavailableError("Incomplete purchase result.")
            validate_contract(contract, result[name])

        if (
            result["order"]["order_id"] != str(order_id)
            or result["order"]["task_id"] != task_id
            or result["order"]["company_id"] != principal.company_id
            or result["order"]["user_id"] != principal.user_id
            or result["payment"]["status"] != "confirmed"
            or result["order"]["status"] != "fulfilled"
        ):
            raise PaymentUnavailableError("Invalid purchase result.")

        task = tasks.get(principal, task_id)
        result["plan_usage"] = simulate_plan(task, result)
        return result
    except DOMAIN_ERRORS as error:
        raise translate_error(error) from error


@router.post("/{task_id}/purchase/approve")
def approve_purchase(
    task_id: str,
    payload: PaymentReference,
    principal: PrincipalDep,
    tasks: TasksDep,
    payments: PaymentsDep,
) -> dict[str, Any]:
    try:
        order = verify_order(
            principal,
            task_id,
            str(payload.order_id),
            tasks,
            payments,
        )

        authorization = payments.authorize(order["order_id"])
        validate_contract("Authorization", authorization)

        if (
            authorization["authorization_id"] != str(payload.authorization_id)
            or authorization["order_id"] != order["order_id"]
            or authorization["company_id"] != principal.company_id
            or authorization["user_id"] != principal.user_id
            or authorization["payment_terms"] != order["offer_snapshot"]["payment_terms"]
        ):
            raise PurchaseNotAllowedError("Authorization binding mismatch.")

        approved = payments.approve(str(payload.authorization_id))
        validate_contract("Authorization", approved)

        if (
            approved["authorization_id"] != str(payload.authorization_id)
            or approved["order_id"] != order["order_id"]
            or approved["company_id"] != principal.company_id
            or approved["user_id"] != principal.user_id
            or approved["payment_terms"] != authorization["payment_terms"]
            or approved["status"] != "approved"
            or (
                approved["human_approval_required"] and approved["approved_by"] != principal.user_id
            )
        ):
            raise PaymentUnavailableError("Invalid approval result.")

        return approved
    except DOMAIN_ERRORS as error:
        raise translate_error(error) from error


@router.post("/{task_id}/purchase/run")
def run_purchase(
    task_id: str,
    principal: PrincipalDep,
    tasks: TasksDep,
    payments: PaymentsDep,
) -> dict[str, Any]:
    try:
        service = PurchaseService(
            OrderIntentService(tasks),
            payments,
        )
        return service.run(principal, task_id)
    except DOMAIN_ERRORS as error:
        raise translate_error(error) from error
