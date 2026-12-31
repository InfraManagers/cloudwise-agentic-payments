import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from buyer.models.decision import DecisionAction
from buyer.services.capacity import calculate_required_capacity
from buyer.services.decision_engine import decide

EXAMPLES = Path(__file__).resolve().parents[2] / "contracts" / "examples"


@pytest.fixture
def assessment() -> dict[str, Any]:
    data = json.loads((EXAMPLES / "order-request.json").read_text(encoding="utf-8-sig"))
    result: dict[str, Any] = data["assessment"]
    return result


@pytest.fixture
def offers() -> list[dict[str, Any]]:
    template = json.loads((EXAMPLES / "offer.json").read_text(encoding="utf-8-sig"))
    result: list[dict[str, Any]] = []

    for memory, cost in (
        (8, 50000),
        (16, 72000),
        (32, 90000),
    ):
        offer = deepcopy(template)
        offer["offer_id"] = f"ec2-{memory:02d}"
        offer["target_configuration"]["memory_gib"] = memory
        offer["estimated_monthly_cost_brl_cents"] = cost
        offer["available"] = True
        result.append(offer)

    return result


def run_decision(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> Any:
    return decide(
        assessment,
        offers,
        provider="AWS",
        category="hosting",
        service="EC2",
    )


def test_required_capacity(assessment: dict[str, Any]) -> None:
    result = calculate_required_capacity(assessment)

    assert result.vcpu == 8
    assert result.memory_gib == 16
    assert result.storage_gib == 100


def test_selects_best_compatible_offer(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.OPTIMIZE
    assert result.recommended_offer_id == "ec2-16"
    assert result.recommended_offer_version == 1
    assert result.monthly_savings_brl_cents == 18000
    assert result.annual_savings_brl_cents == 216000
    assert result.requires_technical_validation is True
    assert result.payment_authorized is False


def test_context_change_changes_decision(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    assessment["utilization"]["peak_memory_gib_used"] = 18

    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.MAINTAIN
    assert result.required_capacity.memory_gib == 22
    assert result.recommended_offer_id is None
    assert result.monthly_savings_brl_cents == 0


def test_insufficient_capacity(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    assessment["utilization"]["peak_memory_gib_used"] = 30

    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.NO_COMPATIBLE_OFFER
    assert result.required_capacity.memory_gib == 36
    assert result.payment_authorized is False


def test_cheapest_offer_is_not_necessarily_compatible(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    result = run_decision(assessment, offers)

    cheapest = next(item for item in result.evaluations if item.offer_id == "ec2-08")

    assert cheapest.technically_compatible is False
    assert "Insufficient memory capacity." in cheapest.reasons


@pytest.mark.parametrize(
    ("resource", "value"),
    [
        ("vcpu", 4),
        ("memory_gib", 8),
        ("storage_gib", 50),
    ],
)
def test_rejects_insufficient_resources(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
    resource: str,
    value: int,
) -> None:
    offers[1]["target_configuration"][resource] = value

    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.MAINTAIN
    assert result.recommended_offer_id is None


def test_unavailable_offer_is_not_selected(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    offers[1]["available"] = False

    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.MAINTAIN
    assert result.recommended_offer_id is None


def test_empty_catalog(
    assessment: dict[str, Any],
) -> None:
    result = run_decision(assessment, [])

    assert result.action == DecisionAction.MAINTAIN
    assert result.payment_authorized is False


@pytest.mark.parametrize("cost", [90000, 100000])
def test_no_positive_savings(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
    cost: int,
) -> None:
    offers[1]["estimated_monthly_cost_brl_cents"] = cost

    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.MAINTAIN
    assert result.monthly_savings_brl_cents == 0


def test_invalid_catalog(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    del offers[1]["payment_terms"]

    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.INSUFFICIENT_DATA
    assert result.payment_authorized is False


def test_duplicate_offer_identity(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    offers.append(deepcopy(offers[1]))

    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.INSUFFICIENT_DATA


def test_unsupported_service(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    result = decide(
        assessment,
        offers,
        provider="AWS",
        category="hosting",
        service="Lightsail",
    )

    assert result.action == DecisionAction.INSUFFICIENT_DATA
    assert result.payment_authorized is False


def test_inconsistent_utilization(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    assessment["utilization"]["peak_memory_gib_used"] = 40

    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.INSUFFICIENT_DATA


def test_invalid_utilization_period(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    utilization = assessment["utilization"]
    utilization["period_start"] = utilization["period_end"]

    result = run_decision(assessment, offers)

    assert result.action == DecisionAction.INSUFFICIENT_DATA


def test_deterministic_selection(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
) -> None:
    first = run_decision(assessment, offers)
    second = run_decision(assessment, list(reversed(offers)))

    assert first.action == second.action
    assert first.recommended_offer_id == second.recommended_offer_id
    assert first.monthly_savings_brl_cents == second.monthly_savings_brl_cents
    assert first.payment_authorized is False
    assert second.payment_authorized is False
