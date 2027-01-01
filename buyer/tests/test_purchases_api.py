"""Financial API and purchased plan integration tests."""

import json
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from buyer.adapters.payment_client import (
    PaymentClient,
    PaymentRejectedError,
    PaymentUnavailableError,
)
from buyer.api.company import require_principal
from buyer.api.purchases import get_payment_client
from buyer.api.tasks import get_task_service
from buyer.core.config import Settings
from buyer.main import create_app
from buyer.models.analysis import AnalysisRequest, AnalysisResponse
from buyer.models.decision import (
    Capacity,
    DecisionAction,
    DecisionResult,
    OfferEvaluation,
)
from buyer.models.identity import Principal
from buyer.models.task import Task
from buyer.repositories.tasks import MemoryTaskRepository
from buyer.services.plan_usage import simulate_plan
from buyer.services.tasks import TaskService

FIXTURE = Path(__file__).parent / "fixtures/confirmed_purchase.json"

Context = tuple[
    TestClient,
    Mock,
    Task,
    dict[str, Any],
    dict[str, Any],
]


@pytest.fixture
def context() -> Context:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    result = data["result"]
    authorization = data["authorization"]
    order = result["order"]
    offer = order["offer_snapshot"]

    capacity = Capacity(
        vcpu=8,
        memory_gib=16,
        storage_gib=100,
    )

    evaluation = OfferEvaluation(
        offer_id=offer["offer_id"],
        offer_version=offer["version"],
        target_configuration=capacity,
        technically_compatible=True,
        available=True,
        monthly_cost_brl_cents=72000,
        monthly_savings_brl_cents=18000,
        annual_savings_brl_cents=216000,
        reasons=("Compatible capacity.",),
    )

    decision = DecisionResult(
        action=DecisionAction.OPTIMIZE,
        required_capacity=capacity,
        current_monthly_cost_brl_cents=90000,
        recommended_offer_id=offer["offer_id"],
        recommended_offer_version=offer["version"],
        monthly_savings_brl_cents=18000,
        annual_savings_brl_cents=216000,
        evaluations=(evaluation,),
        reasons=("Optimization recommended.",),
    )

    task = Task(
        task_id=order["task_id"],
        company_id=order["company_id"],
        user_id=order["user_id"],
        resource_id=order["resource_id"],
        request=AnalysisRequest(
            assessment=order["assessment"],
        ),
        analysis=AnalysisResponse(
            decision=decision,
            explanation="Optimization recommended.",
            explanation_source="deterministic",
        ),
        created_at=order["created_at"],
    )

    principal = Principal(
        company_id=task.company_id,
        user_id=task.user_id,
    )

    repository = MemoryTaskRepository()
    repository.create(task)
    tasks = TaskService(repository)

    pending = deepcopy(order)
    pending.update(
        status="awaiting_payment",
        payment_id=None,
        delivery_id=None,
    )

    payments = Mock(spec=PaymentClient)
    payments.configure_budget.return_value = {"configured": True}
    payments.get_budget.return_value = {"reserved_units": 1000000}
    payments.create_order.return_value = pending
    payments.get_order.return_value = pending
    payments.authorize.return_value = deepcopy(authorization)
    payments.approve.return_value = deepcopy(authorization)
    payments.execute.return_value = {"phase": "submitted"}
    payments.get_payment.return_value = result["payment"]
    payments.confirm.return_value = result
    payments.get_result.return_value = result

    app = create_app(Settings(app_env="test"))

    app.dependency_overrides[require_principal] = lambda: principal
    app.dependency_overrides[get_task_service] = lambda: tasks
    app.dependency_overrides[get_payment_client] = lambda: payments

    return TestClient(app), payments, task, result, authorization


def prefix(task: Task) -> str:
    return f"/tasks/{task.task_id}/purchase"


def reference(
    result: dict[str, Any],
    authorization: dict[str, Any],
) -> dict[str, str]:
    return {
        "order_id": result["order"]["order_id"],
        "authorization_id": authorization["authorization_id"],
    }


def test_payment_client_dependency() -> None:
    client = get_payment_client(
        HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="test-token",
        ),
        Settings(app_env="test"),
    )

    assert client.token == "test-token"


def test_payment_client_requires_token() -> None:
    with pytest.raises(HTTPException) as error:
        get_payment_client(None, Settings(app_env="test"))

    assert error.value.status_code == 401


def test_prepare_purchase(context: Context) -> None:
    client, payments, task, _, _ = context

    response = client.post(f"{prefix(task)}/prepare")

    assert response.status_code == 200, response.text
    assert response.json()["requires_recovery"] is False

    payload, key = payments.create_order.call_args.args

    assert payload["task_id"] == task.task_id
    assert payload["offer_id"] == "ec2-16"
    assert key == f"cloudwise-order:{task.task_id}"

    payments.execute.assert_not_called()


def test_run_automatically_executes(context: Context) -> None:
    client, payments, task, result, authorization = context

    response = client.post(f"{prefix(task)}/run")

    assert response.status_code == 200, response.text
    assert response.json()["execution_status"] == "execution_requested"

    payments.execute.assert_called_once_with(
        result["order"]["order_id"],
        authorization["authorization_id"],
    )


def test_run_waits_for_approval(context: Context) -> None:
    client, payments, task, _, _ = context

    payments.authorize.return_value.update(
        status="awaiting_approval",
        human_approval_required=True,
        approved_by=None,
        approved_at=None,
    )

    response = client.post(f"{prefix(task)}/run")

    assert response.status_code == 200, response.text
    assert response.json()["execution_status"] == "awaiting_human_approval"
    payments.execute.assert_not_called()


def test_existing_order_requires_recovery(context: Context) -> None:
    client, payments, task, result, _ = context

    payments.create_order.return_value = result["order"]

    response = client.post(f"{prefix(task)}/run")

    assert response.status_code == 200, response.text
    assert response.json()["execution_status"] == "recovery_required"

    payments.authorize.assert_not_called()
    payments.execute.assert_not_called()


@pytest.mark.parametrize(
    "field",
    ["task_id", "company_id", "user_id", "resource_id"],
)
def test_prepare_rejects_foreign_order(
    context: Context,
    field: str,
) -> None:
    client, payments, task, _, _ = context

    payments.create_order.return_value[field] = "foreign-value"

    response = client.post(f"{prefix(task)}/prepare")

    assert response.status_code == 503
    payments.execute.assert_not_called()


def test_prepare_rejects_wrong_offer(context: Context) -> None:
    client, payments, task, _, _ = context

    payments.create_order.return_value["offer_snapshot"]["offer_id"] = "ec2-08"

    response = client.post(f"{prefix(task)}/prepare")

    assert response.status_code == 503
    payments.execute.assert_not_called()


def test_prepare_rejects_wrong_authorization(context: Context) -> None:
    client, payments, task, _, _ = context

    payments.authorize.return_value["company_id"] = "foreign-company"

    response = client.post(f"{prefix(task)}/prepare")

    assert response.status_code == 503
    payments.execute.assert_not_called()


def test_execute_endpoint(context: Context) -> None:
    client, payments, task, result, authorization = context

    response = client.post(
        f"{prefix(task)}/execute",
        json=reference(result, authorization),
    )

    assert response.status_code == 200
    assert response.json()["phase"] == "submitted"

    payments.execute.assert_called_once_with(
        result["order"]["order_id"],
        authorization["authorization_id"],
    )


def test_status_endpoint(context: Context) -> None:
    client, payments, task, result, _ = context
    order_id = result["order"]["order_id"]

    response = client.get(f"{prefix(task)}/{order_id}/status")

    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"
    payments.execute.assert_not_called()


def test_confirm_endpoint(context: Context) -> None:
    client, payments, task, result, _ = context
    order_id = result["order"]["order_id"]

    response = client.post(
        f"{prefix(task)}/confirm",
        json={"order_id": order_id},
    )

    assert response.status_code == 200
    assert response.json()["order"]["status"] == "fulfilled"

    payments.confirm.assert_called_once_with(order_id)
    payments.execute.assert_not_called()


def test_result_uses_purchased_plan(context: Context) -> None:
    client, payments, task, result, _ = context
    order_id = result["order"]["order_id"]

    response = client.get(f"{prefix(task)}/{order_id}/result")

    assert response.status_code == 200, response.text

    usage = response.json()["plan_usage"]

    assert usage["status"] == "simulated"
    assert usage["capacity_validation_passed"] is True
    assert usage["simulated_configuration"]["memory_gib"] == 16
    assert usage["estimated_monthly_savings_brl_cents"] == 18000
    assert usage["estimated_annual_savings_brl_cents"] == 216000
    assert usage["estimated_savings_percentage"] == 20.0
    assert usage["infrastructure_modified"] is False

    payments.execute.assert_not_called()


def test_human_approval_endpoint(context: Context) -> None:
    client, payments, task, result, authorization = context

    payments.authorize.return_value.update(
        status="awaiting_approval",
        human_approval_required=True,
        approved_by=None,
        approved_at=None,
    )

    payments.approve.return_value.update(
        status="approved",
        human_approval_required=True,
        approved_by=task.user_id,
    )

    response = client.post(
        f"{prefix(task)}/approve",
        json=reference(result, authorization),
    )

    assert response.status_code == 200, response.text
    assert response.json()["approved_by"] == task.user_id

    payments.approve.assert_called_once_with(authorization["authorization_id"])

    payments.execute.assert_not_called()


def test_approval_rejects_wrong_authorization(context: Context) -> None:
    client, payments, task, result, authorization = context

    payload = reference(result, authorization)
    payload["authorization_id"] = "11111111-1111-4111-8111-111111111111"

    response = client.post(
        f"{prefix(task)}/approve",
        json=payload,
    )

    assert response.status_code == 403
    payments.approve.assert_not_called()


def test_approval_rejects_wrong_owner(context: Context) -> None:
    client, payments, task, result, authorization = context

    payments.approve.return_value.update(
        human_approval_required=True,
        approved_by="foreign-user",
    )

    response = client.post(
        f"{prefix(task)}/approve",
        json=reference(result, authorization),
    )

    assert response.status_code == 503
    payments.execute.assert_not_called()


@pytest.mark.parametrize(
    "operation",
    ["execute", "confirm", "approve", "status", "result"],
)
def test_foreign_order_is_blocked(
    context: Context,
    operation: str,
) -> None:
    client, payments, task, result, authorization = context

    payments.get_order.return_value["company_id"] = "foreign-company"

    payload = reference(result, authorization)
    order_id = payload["order_id"]

    if operation in {"status", "result"}:
        response = client.get(f"{prefix(task)}/{order_id}/{operation}")
    else:
        if operation == "confirm":
            payload.pop("authorization_id")

        response = client.post(
            f"{prefix(task)}/{operation}",
            json=payload,
        )

    assert response.status_code == 404

    payments.execute.assert_not_called()
    payments.approve.assert_not_called()
    payments.confirm.assert_not_called()


def test_unknown_task_is_blocked(context: Context) -> None:
    client, payments, _, _, _ = context

    response = client.post("/tasks/unknown/purchase/run")

    assert response.status_code == 404
    payments.configure_budget.assert_not_called()


def test_purchase_not_allowed(context: Context) -> None:
    client, payments, task, _, _ = context

    decision = task.analysis.decision.model_copy(update={"action": DecisionAction.MAINTAIN})

    modified = task.model_copy(
        update={"analysis": task.analysis.model_copy(update={"decision": decision})}
    )

    repository = MemoryTaskRepository()
    repository.create(modified)

    from typing import cast

    from fastapi import FastAPI

    cast(FastAPI, client.app).dependency_overrides[get_task_service] = lambda: TaskService(
        repository
    )

    response = client.post(f"{prefix(task)}/run")

    assert response.status_code == 403
    payments.configure_budget.assert_not_called()


@pytest.mark.parametrize("status", [403, 409, 429])
def test_financial_rejection_is_propagated(
    context: Context,
    status: int,
) -> None:
    client, payments, task, _, _ = context

    payments.configure_budget.side_effect = PaymentRejectedError(status)

    response = client.post(f"{prefix(task)}/prepare")

    assert response.status_code == status
    payments.execute.assert_not_called()


def test_uncertain_payment_is_not_retried(context: Context) -> None:
    client, payments, task, _, _ = context

    payments.execute.side_effect = PaymentUnavailableError()

    response = client.post(f"{prefix(task)}/run")

    assert response.status_code == 503
    payments.execute.assert_called_once()


@pytest.mark.parametrize(
    "field",
    ["company_id", "order_id", "transaction_hash"],
)
def test_plan_binding_mismatch(
    context: Context,
    field: str,
) -> None:
    _, _, task, result, _ = context

    modified = deepcopy(result)

    replacements = {
        "company_id": "foreign-company",
        "order_id": "11111111-1111-4111-8111-111111111111",
        "transaction_hash": "0x" + "99" * 32,
    }

    modified["receipt"][field] = replacements[field]

    with pytest.raises(PaymentUnavailableError):
        simulate_plan(task, modified)


def test_plan_requires_sufficient_capacity(context: Context) -> None:
    _, _, task, result, _ = context

    decision = task.analysis.decision.model_copy(
        update={
            "required_capacity": Capacity(
                vcpu=8,
                memory_gib=24,
                storage_gib=100,
            )
        }
    )

    modified = task.model_copy(
        update={"analysis": task.analysis.model_copy(update={"decision": decision})}
    )

    with pytest.raises(PaymentUnavailableError):
        simulate_plan(modified, result)


def test_plan_rejects_invalid_savings(context: Context) -> None:
    _, _, task, result, _ = context

    modified = deepcopy(result)
    modified["delivery"]["estimated_monthly_savings_brl_cents"] = 50000

    with pytest.raises(PaymentUnavailableError):
        simulate_plan(task, modified)


def test_plan_requires_delivery(context: Context) -> None:
    _, _, task, result, _ = context

    modified = deepcopy(result)
    modified.pop("delivery")

    with pytest.raises(PaymentUnavailableError):
        simulate_plan(task, modified)


def test_result_rejects_incomplete_delivery(context: Context) -> None:
    client, payments, task, result, _ = context

    modified = deepcopy(result)
    modified.pop("delivery")

    payments.get_result.return_value = modified

    order_id = result["order"]["order_id"]

    response = client.get(f"{prefix(task)}/{order_id}/result")

    assert response.status_code == 503


def test_result_rejects_foreign_company(context: Context) -> None:
    client, payments, task, result, _ = context

    modified = deepcopy(result)
    modified["order"]["company_id"] = "foreign-company"

    payments.get_result.return_value = modified

    order_id = result["order"]["order_id"]

    response = client.get(f"{prefix(task)}/{order_id}/result")

    assert response.status_code == 503
