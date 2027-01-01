"""HTTP contract tests for the AgentCore runtime."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from buyer.adapters.seller_client import SellerUnavailableError
from buyer.agent.runtime import app
from buyer.models.analysis import AnalysisRequest
from buyer.models.contracts import ContractValidationError

client = TestClient(app)


def test_ping() -> None:
    response = client.get("/ping")

    assert response.status_code == 200
    assert response.json() == {"status": "Healthy"}


def test_invocation() -> None:
    payload = AnalysisRequest(assessment={})

    result = {
        "decision": {
            "action": "insufficient_data",
            "current_monthly_cost_brl_cents": 0,
            "reasons": ["Dados insuficientes."],
        },
        "explanation": "Dados insuficientes.",
        "explanation_source": "deterministic",
        "payment_authorized": False,
        "purchase_executed": False,
    }

    with patch("buyer.agent.runtime.AnalysisService") as service:
        service.return_value.analyze.return_value = result

        response = client.post(
            "/invocations",
            json=payload.model_dump(mode="json"),
        )

        service.return_value.analyze.assert_called_once_with(payload)

    assert response.status_code == 200
    assert response.json()["payment_authorized"] is False
    assert response.json()["purchase_executed"] is False


def test_rejects_invalid_payload() -> None:
    with patch("buyer.agent.runtime.AnalysisService") as service:
        response = client.post("/invocations", json={})

        assert response.status_code == 422
        service.assert_not_called()


def test_handles_invalid_assessment() -> None:
    with patch("buyer.agent.runtime.AnalysisService") as service:
        service.return_value.analyze.side_effect = ContractValidationError("Invalid assessment")

        response = client.post(
            "/invocations",
            json={"assessment": {}},
        )

    assert response.status_code == 422
    assert response.json()["detail"] == ("Invalid infrastructure assessment.")


def test_handles_unavailable_seller() -> None:
    with patch("buyer.agent.runtime.AnalysisService") as service:
        service.return_value.analyze.side_effect = SellerUnavailableError("Seller unavailable")

        response = client.post(
            "/invocations",
            json={"assessment": {}},
        )

    assert response.status_code == 503
    assert response.json()["detail"] == "Seller catalog unavailable."
