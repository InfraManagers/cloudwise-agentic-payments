"""Tests for the infrastructure analysis API."""

from fastapi.testclient import TestClient

from buyer.core.config import Settings
from buyer.main import create_app


def test_analysis_route_registered() -> None:
    client = TestClient(create_app(Settings(app_env="development")))

    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/analysis" in response.json()["paths"]


def test_invalid_assessment() -> None:
    client = TestClient(create_app(Settings(app_env="development")))

    response = client.post("/analysis", json={"assessment": {}})

    assert response.status_code == 422


def test_reject_identity_override() -> None:
    client = TestClient(create_app(Settings(app_env="development")))

    response = client.post(
        "/analysis",
        json={
            "assessment": {},
            "company_id": "another-company",
            "user_id": "another-user",
        },
    )

    assert response.status_code == 422


def test_production_analysis_fails_closed() -> None:
    client = TestClient(create_app(Settings(app_env="production")))

    response = client.post("/analysis", json={"assessment": {}})

    assert response.status_code == 503
