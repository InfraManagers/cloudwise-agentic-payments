"""Integration tests for the use of a purchased optimization plan."""

from copy import deepcopy

import pytest

from buyer.adapters.payment_client import PaymentUnavailableError
from buyer.models.analysis import AnalysisRequest, AnalysisResponse
from buyer.models.decision import (
    Capacity,
    DecisionAction,
    DecisionResult,
    OfferEvaluation,
)
from buyer.models.task import Task
from buyer.services.plan_usage import simulate_plan
from payments.tests import test_fulfillment as fulfillment_tests


@pytest.fixture
def context():
    fixture = fulfillment_tests.FulfillmentTest()
    fixture.setUp()

    result = fixture.confirm()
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
            assessment=order["assessment"]
        ),
        analysis=AnalysisResponse(
            decision=decision,
            explanation="Optimization recommended.",
            explanation_source="deterministic",
        ),
        created_at=order["created_at"],
    )

    return fixture, task, result


def test_confirmed_plan_is_used(context):
    fixture, task, result = context

    usage = simulate_plan(task, result)

    assert usage["status"] == "simulated"
    assert usage["previous_configuration"]["memory_gib"] == 32
    assert usage["simulated_configuration"]["memory_gib"] == 16
    assert usage["capacity_validation_passed"] is True
    assert usage["estimated_monthly_savings_brl_cents"] == 18000
    assert usage["estimated_annual_savings_brl_cents"] == 216000
    assert usage["estimated_savings_percentage"] == 20.0
    assert usage["infrastructure_modified"] is False
    assert usage["requires_real_environment_validation"] is True

    assert usage["transaction_hash"] == result["payment"]["transaction_hash"]

    budget = fixture.service.budget(fixture.principal)
    assert budget["confirmed_units"] == 1_000_000
    assert budget["reserved_units"] == 0


def test_repeated_usage_does_not_charge_again(context):
    fixture, task, result = context

    first = simulate_plan(task, result)
    recovered = fixture.confirm()
    second = simulate_plan(task, recovered)

    assert first == second
    assert recovered == result

    budget = fixture.service.budget(fixture.principal)
    assert budget["confirmed_units"] == 1_000_000


@pytest.mark.parametrize(
    "field",
    ["company_id", "user_id", "task_id", "resource_id"],
)
def test_foreign_task_cannot_use_plan(context, field):
    _, task, result = context

    foreign = task.model_copy(
        update={field: "foreign-identifier"}
    )

    with pytest.raises(PaymentUnavailableError):
        simulate_plan(foreign, result)


def test_insufficient_capacity_is_blocked(context):
    _, task, result = context

    required = Capacity(
        vcpu=8,
        memory_gib=24,
        storage_gib=100,
    )

    decision = task.analysis.decision.model_copy(
        update={"required_capacity": required}
    )

    modified = task.model_copy(
        update={
            "analysis": task.analysis.model_copy(
                update={"decision": decision}
            )
        }
    )

    with pytest.raises(
        PaymentUnavailableError,
        match="Insufficient target capacity",
    ):
        simulate_plan(modified, result)


def test_incorrect_savings_are_blocked(context):
    _, task, result = context

    modified = deepcopy(result)
    modified["delivery"]["estimated_monthly_savings_brl_cents"] = 50000

    with pytest.raises(
        PaymentUnavailableError,
        match="Invalid optimization estimates",
    ):
        simulate_plan(task, modified)


def test_different_transaction_is_blocked(context):
    _, task, result = context

    modified = deepcopy(result)
    modified["receipt"]["transaction_hash"] = "0x" + "99" * 32

    with pytest.raises(PaymentUnavailableError):
        simulate_plan(task, modified)


def test_incomplete_delivery_is_blocked(context):
    _, task, result = context

    modified = deepcopy(result)
    modified.pop("delivery")

    with pytest.raises(
        PaymentUnavailableError,
        match="Incomplete purchase result",
    ):
        simulate_plan(task, modified)
