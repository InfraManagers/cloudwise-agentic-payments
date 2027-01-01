"""Task persistence and ownership tests."""

import json
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import Mock

import pytest

from buyer.adapters.task_access import TaskAccessAdapter
from buyer.models.analysis import AnalysisRequest, AnalysisResponse
from buyer.models.decision import DecisionAction, DecisionResult
from buyer.models.identity import Principal
from buyer.models.task import Task
from buyer.repositories.tasks import (
    DynamoTaskRepository,
    MemoryTaskRepository,
    TaskConflictError,
    TaskTooLargeError,
    TaskUnavailableError,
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
def task_service() -> TaskService:
    return TaskService(MemoryTaskRepository())


@pytest.fixture
def task(task_service: TaskService) -> Task:
    example = json.loads(
        (ROOT / "contracts/examples/order-request.json").read_text(encoding="utf-8")
    )

    request = AnalysisRequest(
        assessment=example["assessment"],
    )

    analysis = AnalysisResponse(
        decision=DecisionResult(
            action=DecisionAction.MAINTAIN,
            current_monthly_cost_brl_cents=90000,
            reasons=("Maintain current infrastructure.",),
        ),
        explanation="Maintain current infrastructure.",
        explanation_source="deterministic",
    )

    return task_service.create(
        ALPHA,
        example["resource_id"],
        request,
        analysis,
    )


def test_task_is_bound_to_authenticated_principal(
    task: Task,
    task_service: TaskService,
) -> None:
    assert task.task_id
    assert task.company_id == ALPHA.company_id
    assert task.user_id == ALPHA.user_id
    assert task.status == "analyzed"
    assert task.analysis.payment_authorized is False
    assert task.analysis.purchase_executed is False

    assert task_service.get(ALPHA, task.task_id) == task
    assert task_service.can_access_task(ALPHA, task.task_id)


def test_cross_company_access_is_blocked(
    task: Task,
    task_service: TaskService,
) -> None:
    assert not task_service.can_access_task(BETA, task.task_id)

    with pytest.raises(TaskNotFoundError):
        task_service.get(BETA, task.task_id)


def test_different_user_cannot_access_task(
    task: Task,
    task_service: TaskService,
) -> None:
    attacker = Principal(
        company_id=ALPHA.company_id,
        user_id="another-user",
    )

    assert not task_service.can_access_task(
        attacker,
        task.task_id,
    )


def test_unknown_task_is_not_accessible(
    task_service: TaskService,
) -> None:
    assert not task_service.can_access_task(ALPHA, "unknown")

    with pytest.raises(TaskNotFoundError):
        task_service.get(ALPHA, "unknown")


def test_existing_task_cannot_be_overwritten(task: Task) -> None:
    repository = MemoryTaskRepository()
    repository.create(task)

    with pytest.raises(TaskConflictError):
        repository.create(task)


def test_dynamo_task_write_is_conditional(task: Task) -> None:
    table = Mock()
    repository = DynamoTaskRepository(table)

    repository.create(task)

    table.put_item.assert_called_once_with(
        Item={
            "pk": f"COMPANY#{task.company_id}",
            "sk": f"TASK#{task.task_id}",
            "task_json": task.model_dump_json(),
        },
        ConditionExpression="attribute_not_exists(pk)",
    )


def test_dynamo_task_lookup_is_company_scoped(task: Task) -> None:
    table = Mock()
    table.get_item.return_value = {
        "Item": {
            "task_json": task.model_dump_json(),
        }
    }

    repository = DynamoTaskRepository(table)

    assert repository.get(ALPHA, task.task_id) == task

    table.get_item.assert_called_once_with(
        Key={
            "pk": f"COMPANY#{ALPHA.company_id}",
            "sk": f"TASK#{task.task_id}",
        },
        ConsistentRead=True,
    )


def test_dynamo_rejects_inconsistent_ownership(task: Task) -> None:
    table = Mock()
    table.get_item.return_value = {
        "Item": {
            "task_json": task.model_dump_json(),
        }
    }

    repository = DynamoTaskRepository(table)

    assert repository.get(BETA, task.task_id) is None


def test_corrupted_task_fails_closed() -> None:
    table = Mock()
    table.get_item.return_value = {"Item": {"task_json": "invalid-json"}}

    repository = DynamoTaskRepository(table)

    with pytest.raises(TaskUnavailableError):
        repository.get(ALPHA, "task-alpha")


def test_oversized_task_is_not_persisted(task: Task) -> None:
    table = Mock()
    repository = DynamoTaskRepository(table)

    analysis = task.analysis.model_copy(update={"explanation": "x" * (400 * 1024)})

    oversized = task.model_copy(update={"analysis": analysis})

    with pytest.raises(TaskTooLargeError):
        repository.create(oversized)

    table.put_item.assert_not_called()


@dataclass(frozen=True)
class SellerPrincipal:
    company_id: str
    user_id: str


def test_external_principal_can_access_owned_task(
    task: Task,
    task_service: TaskService,
) -> None:
    adapter = TaskAccessAdapter(task_service)

    principal = SellerPrincipal(
        company_id=task.company_id,
        user_id=task.user_id,
    )

    assert adapter(principal, task.task_id)


@pytest.mark.parametrize(
    "company_id,user_id",
    [
        ("company-beta", "user-beta"),
        ("company-alpha", "user-beta"),
        ("", "user-alpha"),
        ("company-alpha", ""),
    ],
)
def test_external_principal_cannot_access_foreign_task(
    task: Task,
    task_service: TaskService,
    company_id: str,
    user_id: str,
) -> None:
    adapter = TaskAccessAdapter(task_service)

    assert not adapter(
        SellerPrincipal(
            company_id=company_id,
            user_id=user_id,
        ),
        task.task_id,
    )


def test_external_task_access_propagates_storage_failure() -> None:
    repository = Mock()
    repository.get.side_effect = TaskUnavailableError()

    adapter = TaskAccessAdapter(TaskService(repository))

    with pytest.raises(TaskUnavailableError):
        adapter(
            SellerPrincipal(
                company_id="company-alpha",
                user_id="user-alpha",
            ),
            "task-alpha",
        )
