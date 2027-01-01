"""Authenticated company API integration tests."""

from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from buyer.api.company import get_identity_service
from buyer.core.auth import require_user
from buyer.core.config import Settings
from buyer.main import create_app
from buyer.models.identity import AuthenticatedUser
from buyer.repositories.ownership import MemoryOwnershipRepository
from buyer.services.identity import IdentityService


@pytest.fixture
def client() -> TestClient:
    app = create_app(Settings(app_env="test"))
    service = IdentityService(MemoryOwnershipRepository())

    app.dependency_overrides[get_identity_service] = lambda: service

    return TestClient(app)


def authenticate(client: TestClient, user_id: str) -> None:
    cast(FastAPI, client.app).dependency_overrides[require_user] = lambda: AuthenticatedUser(
        user_id=user_id
    )


def test_unauthenticated_requests_are_blocked(
    client: TestClient,
) -> None:
    assert client.get("/company").status_code == 401

    response = client.post(
        "/company",
        json={"name": "Company Alpha"},
    )

    assert response.status_code == 401


def test_company_registration_and_lookup(client: TestClient) -> None:
    authenticate(client, "user-alpha")

    assert client.get("/company").status_code == 404

    created = client.post(
        "/company",
        json={"name": "Company Alpha"},
    )

    assert created.status_code == 201
    assert created.json()["owner_user_id"] == "user-alpha"

    retrieved = client.get("/company")

    assert retrieved.status_code == 200
    assert retrieved.json() == created.json()


def test_duplicate_registration_returns_conflict(
    client: TestClient,
) -> None:
    authenticate(client, "user-alpha")

    payload = {"name": "Company Alpha"}

    assert client.post("/company", json=payload).status_code == 201
    assert client.post("/company", json=payload).status_code == 409


@pytest.mark.parametrize(
    "field",
    ["company_id", "owner_user_id", "user_id"],
)
def test_identity_cannot_be_supplied_by_client(
    client: TestClient,
    field: str,
) -> None:
    authenticate(client, "user-alpha")

    response = client.post(
        "/company",
        json={
            "name": "Company Alpha",
            field: "victim-identity",
        },
    )

    assert response.status_code == 422
    assert client.get("/company").status_code == 404


def test_company_isolation_between_users(client: TestClient) -> None:
    authenticate(client, "user-alpha")

    first = client.post(
        "/company",
        json={"name": "Company Alpha"},
    )

    assert first.status_code == 201

    authenticate(client, "user-beta")

    assert client.get("/company").status_code == 404

    second = client.post(
        "/company",
        json={"name": "Company Beta"},
    )

    assert second.status_code == 201
    assert first.json()["company_id"] != second.json()["company_id"]

    assert client.get("/company").json() == second.json()

    authenticate(client, "user-alpha")

    assert client.get("/company").json() == first.json()
