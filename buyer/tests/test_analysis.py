"""Tests for deterministic decisions and agent orchestration."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from buyer.adapters.seller_client import SellerClient, SellerUnavailableError
from buyer.core.config import Settings
from buyer.models.analysis import AnalysisRequest
from buyer.models.contracts import ContractValidationError
from buyer.models.decision import DecisionAction
from buyer.services.analysis import AnalysisService
from buyer.tools.optimization_tools import OptimizationTools

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def analysis_request() -> AnalysisRequest:
    payload = json.loads(
        (ROOT / "contracts/examples/order-request.json").read_text(encoding="utf-8-sig")
    )

    return AnalysisRequest(assessment=payload["assessment"])


@pytest.fixture
def seller() -> Mock:
    offer = json.loads((ROOT / "contracts/examples/offer.json").read_text(encoding="utf-8-sig"))

    offer["available"] = True
    client = Mock(spec=SellerClient)
    client.list_offers.return_value = [offer]
    return client


def test_agent_explanation(
    analysis_request: AnalysisRequest,
    seller: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def factory(
        settings: Settings,
        tools: OptimizationTools,
    ) -> Any:
        def invoke(prompt: str) -> str:
            tools.build_tools()[0]()
            return "Economia estimada de R$ 180 por mes."

        return invoke

    monkeypatch.setattr(
        "buyer.services.analysis.create_optimization_agent",
        factory,
    )

    result = AnalysisService(Settings(), seller).analyze(analysis_request)

    assert result.decision.action == DecisionAction.OPTIMIZE
    assert result.decision.recommended_offer_id == "ec2-16"
    assert result.decision.monthly_savings_brl_cents == 18000
    assert result.explanation_source == "bedrock"
    assert result.payment_authorized is False
    assert result.purchase_executed is False
    seller.list_offers.assert_called_once()


def test_agent_without_tool_call(
    analysis_request: AnalysisRequest,
    seller: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent = Mock(return_value="Invented recommendation")

    monkeypatch.setattr(
        "buyer.services.analysis.create_optimization_agent",
        Mock(return_value=agent),
    )

    result = AnalysisService(Settings(), seller).analyze(analysis_request)

    assert result.explanation_source == "deterministic"
    assert result.explanation != "Invented recommendation"
    assert result.decision.recommended_offer_id == "ec2-16"


def test_bedrock_failure(
    analysis_request: AnalysisRequest,
    seller: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "buyer.services.analysis.create_optimization_agent",
        Mock(side_effect=RuntimeError("Bedrock unavailable")),
    )

    result = AnalysisService(Settings(), seller).analyze(analysis_request)

    assert result.explanation_source == "deterministic"
    assert result.decision.action == DecisionAction.OPTIMIZE
    assert result.purchase_executed is False


def test_seller_unavailable(
    analysis_request: AnalysisRequest,
    seller: Mock,
) -> None:
    seller.list_offers.side_effect = SellerUnavailableError("unavailable")

    with pytest.raises(SellerUnavailableError):
        AnalysisService(Settings(), seller).analyze(analysis_request)


def test_invalid_assessment(seller: Mock) -> None:
    with pytest.raises(ContractValidationError):
        AnalysisService(Settings(), seller).analyze(AnalysisRequest(assessment={}))

    seller.list_offers.assert_not_called()


def test_inconsistent_utilization(
    analysis_request: AnalysisRequest,
    seller: Mock,
) -> None:
    analysis_request.assessment["utilization"]["peak_memory_gib_used"] = 100

    result = AnalysisService(Settings(), seller).analyze(analysis_request)

    assert result.decision.action == DecisionAction.INSUFFICIENT_DATA
    assert result.explanation_source == "deterministic"
    assert result.purchase_executed is False


def test_context_changes_decision(
    analysis_request: AnalysisRequest,
    seller: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "buyer.services.analysis.create_optimization_agent",
        Mock(side_effect=RuntimeError("Offline test")),
    )

    service = AnalysisService(Settings(), seller)

    initial = service.analyze(analysis_request)

    analysis_request.assessment["utilization"]["peak_memory_gib_used"] = 18

    updated = service.analyze(analysis_request)

    assert initial.decision.action == DecisionAction.OPTIMIZE
    assert updated.decision.action == DecisionAction.MAINTAIN
    assert updated.decision.recommended_offer_id is None
    assert updated.purchase_executed is False
