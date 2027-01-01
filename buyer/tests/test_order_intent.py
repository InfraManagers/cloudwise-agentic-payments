"""Secure order construction from persisted Buyer decisions."""

import json
from pathlib import Path

import pytest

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
from buyer.services.order_intent import (
    OrderIntentService,
    PurchaseNotAllowedError,
)
from buyer.services.tasks import TaskNotFoundError, TaskService

ROOT = Path(__file__).resolve().parents[2]

ALPHA = Principal(
    company_id="company-alpha",
    user_id="user-alpha",
)

BETA = Principal(
    company_id="company-beta",
    user_id="user-beta",
)


@pytest.fixture
def task() -> Task:
    example = json.loads(
        (ROOT / "contracts/examples/order-request.json").read_text(encoding="utf-8")
    )

    capacity = Capacity(
        vcpu=8,
        memory_gib=16,
        storage_gib=100,
    )

    evaluation = OfferEvaluation(
        offer_id="ec2-16",
        offer_version=1,
        target_configuration=capacity,
        technically_compatible=True,
        available=True,
        monthly_cost_brl_cents=72000,
        monthly_savings_brl_cents=18000,
        annual_savings_brl_cents=216000,
        reasons=("Compatible capacity and positive savings.",),
    )

    decision = DecisionResult(
        action=DecisionAction.OPTIMIZE,
        required_capacity=capacity,
        current_monthly_cost_brl_cents=90000,
        recommended_offer_id="ec2-16",
        recommended_offer_version=1,
        monthly_savings_brl_cents=18000,
        annual_savings_brl_cents=216000,
        evaluations=(evaluation,),
        reasons=("Optimization recommended.",),
    )

    tasks = TaskService(MemoryTaskRepository())

    return tasks.create(
        ALPHA,
        example["resource_id"],
        AnalysisRequest(assessment=example["assessment"]),
        AnalysisResponse(
            decision=decision,
            explanation="Optimization recommended.",
            explanation_source="deterministic",
        ),
    )


def service_for(task: Task) -> OrderIntentService:
    repository = MemoryTaskRepository()
    repository.create(task)

    return OrderIntentService(TaskService(repository))


def test_order_is_built_from_persisted_task(task: Task) -> None:
    service = service_for(task)

    payload, key = service.build(ALPHA, task.task_id)

    assert payload == {
        "task_id": task.task_id,
        "offer_id": "ec2-16",
        "offer_version": 1,
        "resource_id": task.resource_id,
        "assessment": task.request.assessment,
    }

    assert key == f"cloudwise-order:{task.task_id}"


def test_idempotency_key_is_stable(task: Task) -> None:
    service = service_for(task)

    first = service.build(ALPHA, task.task_id)
    second = service.build(ALPHA, task.task_id)

    assert first == second


def test_foreign_task_cannot_generate_order(task: Task) -> None:
    service = service_for(task)

    with pytest.raises(TaskNotFoundError):
        service.build(BETA, task.task_id)


@pytest.mark.parametrize(
    "action",
    [
        DecisionAction.MAINTAIN,
        DecisionAction.NO_COMPATIBLE_OFFER,
        DecisionAction.INSUFFICIENT_DATA,
    ],
)
def test_non_purchase_decisions_are_blocked(
    task: Task,
    action: DecisionAction,
) -> None:
    decision = task.analysis.decision.model_copy(update={"action": action})

    modified = task.model_copy(
        update={"analysis": task.analysis.model_copy(update={"decision": decision})}
    )

    with pytest.raises(PurchaseNotAllowedError):
        service_for(modified).build(ALPHA, task.task_id)


@pytest.mark.parametrize(
    "changes",
    [
        {"recommended_offer_id": None},
        {"recommended_offer_version": None},
        {"monthly_savings_brl_cents": 0},
        {"recommended_offer_id": "unknown-offer"},
        {"recommended_offer_version": 999},
        {"evaluations": ()},
    ],
)
def test_inconsistent_recommendation_is_blocked(
    task: Task,
    changes: dict[str, object],
) -> None:
    decision = task.analysis.decision.model_copy(update=changes)

    modified = task.model_copy(
        update={"analysis": task.analysis.model_copy(update={"decision": decision})}
    )

    with pytest.raises(PurchaseNotAllowedError):
        service_for(modified).build(ALPHA, task.task_id)


@pytest.mark.parametrize(
    "changes",
    [
        {"technically_compatible": False},
        {"available": False},
        {"monthly_savings_brl_cents": 0},
        {"monthly_savings_brl_cents": 100},
    ],
)
def test_ineligible_offer_is_blocked(
    task: Task,
    changes: dict[str, object],
) -> None:
    evaluation = task.analysis.decision.evaluations[0].model_copy(update=changes)

    decision = task.analysis.decision.model_copy(update={"evaluations": (evaluation,)})

    modified = task.model_copy(
        update={"analysis": task.analysis.model_copy(update={"decision": decision})}
    )

    with pytest.raises(PurchaseNotAllowedError):
        service_for(modified).build(ALPHA, task.task_id)


def test_order_payload_cannot_mutate_persisted_task(
    task: Task,
) -> None:
    service = service_for(task)

    payload, _ = service.build(ALPHA, task.task_id)
    payload["assessment"].clear()

    recovered, _ = service.build(ALPHA, task.task_id)

    assert recovered["assessment"] == task.request.assessment
