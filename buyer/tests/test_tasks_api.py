"""Authenticated task API tests."""

import json
from pathlib import Path
from typing import Any, cast
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from buyer.api.company import get_identity_service
from buyer.api.tasks import get_analysis_service, get_task_service
from buyer.core.auth import require_user
from buyer.core.config import Settings
from buyer.main import create_app
from buyer.models.analysis import AnalysisResponse
from buyer.models.decision import DecisionAction, DecisionResult
from buyer.models.identity import AuthenticatedUser
from buyer.repositories.ownership import MemoryOwnershipRepository
from buyer.repositories.tasks import MemoryTaskRepository
from buyer.services.identity import IdentityService
from buyer.services.tasks import TaskService

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def payload() -> dict[str, Any]:
    example = json.loads(
        (ROOT / "contracts/examples/order-request.json").read_text(encoding="utf-8")
    )

    return {
        "resource_id": example["resource_id"],
        "assessment": example["assessment"],
    }


@pytest.fixture
def client() -> TestClient:
    app = create_app(Settings(app_env="test"))

    identity = IdentityService(MemoryOwnershipRepository())
    tasks = TaskService(MemoryTaskRepository())

    analyzer = Mock()
    analyzer.analyze.return_value = AnalysisResponse(
        decision=DecisionResult(
            action=DecisionAction.MAINTAIN,
            current_monthly_cost_brl_cents=90000,
            reasons=("Maintain current infrastructure.",),
        ),
        explanation="Maintain current infrastructure.",
        explanation_source="deterministic",
    )

    app.dependency_overrides[get_identity_service] = lambda: identity
    app.dependency_overrides[get_task_service] = lambda: tasks
    app.dependency_overrides[get_analysis_service] = lambda: analyzer

    return TestClient(app)


def authenticate(client: TestClient, user_id: str) -> None:
    cast(FastAPI, client.app).dependency_overrides[require_user] = lambda: AuthenticatedUser(
        user_id=user_id
    )


def register_company(client: TestClient, user_id: str) -> None:
    authenticate(client, user_id)

    response = client.post(
        "/company",
        json={"name": f"Company {user_id}"},
    )

    assert response.status_code == 201


def test_unauthenticated_task_creation_is_blocked(
    client: TestClient,
    payload: dict[str, Any],
) -> None:
    assert client.post("/tasks", json=payload).status_code == 401


def test_unauthenticated_task_lookup_is_blocked(
    client: TestClient,
) -> None:
    assert client.get("/tasks/unknown").status_code == 401


def test_user_without_company_cannot_create_task(
    client: TestClient,
    payload: dict[str, Any],
) -> None:
    authenticate(client, "user-alpha")

    assert client.post("/tasks", json=payload).status_code == 404


def test_create_and_retrieve_task(
    client: TestClient,
    payload: dict[str, Any],
) -> None:
    register_company(client, "user-alpha")

    created = client.post("/tasks", json=payload)

    assert created.status_code == 201

    task = created.json()

    assert task["user_id"] == "user-alpha"
    assert task["resource_id"] == payload["resource_id"]
    assert task["status"] == "analyzed"
    assert task["analysis"]["payment_authorized"] is False
    assert task["analysis"]["purchase_executed"] is False

    retrieved = client.get(f"/tasks/{task['task_id']}")

    assert retrieved.status_code == 200
    assert retrieved.json() == task


def test_cross_company_task_access_is_blocked(
    client: TestClient,
    payload: dict[str, Any],
) -> None:
    register_company(client, "user-alpha")

    created = client.post("/tasks", json=payload)
    assert created.status_code == 201

    task_id = created.json()["task_id"]

    register_company(client, "user-beta")

    assert client.get(f"/tasks/{task_id}").status_code == 404

    authenticate(client, "user-alpha")

    assert client.get(f"/tasks/{task_id}").status_code == 200


@pytest.mark.parametrize(
    "field",
    ["company_id", "user_id", "task_id", "analysis"],
)
def test_client_cannot_override_task_identity_or_decision(
    client: TestClient,
    payload: dict[str, Any],
    field: str,
) -> None:
    register_company(client, "user-alpha")

    response = client.post(
        "/tasks",
        json={**payload, field: "forged-value"},
    )

    assert response.status_code == 422


def test_unknown_task_returns_not_found(
    client: TestClient,
) -> None:
    register_company(client, "user-alpha")

    assert client.get("/tasks/unknown").status_code == 404
