from fastapi.testclient import TestClient

from buyer.core.config import Settings
from buyer.main import create_app


def test_health_check() -> None:
    with TestClient(create_app(Settings(_env_file=None, app_env="test"))) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "cloudwise-buyer",
        "version": "0.1.0",
    }


def test_production_documentation_is_disabled() -> None:
    settings = Settings(_env_file=None, app_env="production")

    with TestClient(create_app(settings)) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_unknown_route_returns_not_found() -> None:
    with TestClient(create_app(Settings(_env_file=None, app_env="test"))) as client:
        assert client.get("/unknown").status_code == 404
