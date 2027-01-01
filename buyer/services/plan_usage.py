"""Validate and simulate the application of a purchased optimization plan."""

from typing import Any

from buyer.adapters.payment_client import PaymentUnavailableError
from buyer.models.contracts import validate_contract
from buyer.models.task import Task


def simulate_plan(
    task: Task,
    result: dict[str, Any],
) -> dict[str, Any]:
    for name, contract in (
        ("order", "Order"),
        ("payment", "Payment"),
        ("delivery", "Delivery"),
        ("receipt", "Receipt"),
    ):
        if name not in result:
            raise PaymentUnavailableError("Incomplete purchase result.")
        validate_contract(contract, result[name])

    order = result["order"]
    payment = result["payment"]
    delivery = result["delivery"]
    receipt = result["receipt"]
    offer = order["offer_snapshot"]
    assessment = task.request.assessment
    decision = task.analysis.decision

    if (
        order["status"] != "fulfilled"
        or payment["status"] != "confirmed"
        or not payment["transaction_hash"]
        or not payment["confirmed_at"]
        or order["task_id"] != task.task_id
        or order["company_id"] != task.company_id
        or order["user_id"] != task.user_id
        or order["resource_id"] != task.resource_id
        or order["assessment"] != assessment
        or offer["offer_id"] != decision.recommended_offer_id
        or offer["version"] != decision.recommended_offer_version
        or payment["company_id"] != task.company_id
        or delivery["company_id"] != task.company_id
        or receipt["company_id"] != task.company_id
        or receipt["task_id"] != task.task_id
        or payment["order_id"] != order["order_id"]
        or delivery["order_id"] != order["order_id"]
        or receipt["order_id"] != order["order_id"]
        or order["payment_id"] != payment["payment_id"]
        or order["delivery_id"] != delivery["delivery_id"]
        or receipt["payment_id"] != payment["payment_id"]
        or receipt["delivery_id"] != delivery["delivery_id"]
        or receipt["authorization_id"] != payment["authorization_id"]
        or receipt["transaction_hash"] != payment["transaction_hash"]
        or receipt["confirmed_at"] != payment["confirmed_at"]
        or receipt["offer_id"] != offer["offer_id"]
        or receipt["offer_version"] != offer["version"]
        or payment["payment_terms"] != offer["payment_terms"]
        or receipt["payment_terms"] != payment["payment_terms"]
        or delivery["resource_id"] != task.resource_id
        or delivery["previous_configuration"] != assessment["current_configuration"]
        or delivery["recommended_configuration"] != offer["target_configuration"]
    ):
        raise PaymentUnavailableError("Purchased plan binding mismatch.")

    required = decision.required_capacity

    if required is None or decision.action.value != "optimize":
        raise PaymentUnavailableError("Optimization not permitted.")

    target = delivery["recommended_configuration"]

    if (
        target["vcpu"] < required.vcpu
        or target["memory_gib"] < required.memory_gib
        or target["storage_gib"] < required.storage_gib
    ):
        raise PaymentUnavailableError("Insufficient target capacity.")

    current = assessment["current_monthly_cost_brl_cents"]
    estimated = offer["estimated_monthly_cost_brl_cents"]
    savings = current - estimated

    if (
        savings <= 0
        or savings != decision.monthly_savings_brl_cents
        or delivery["current_monthly_cost_brl_cents"] != current
        or delivery["estimated_monthly_cost_brl_cents"] != estimated
        or delivery["estimated_monthly_savings_brl_cents"] != savings
        or delivery["restrictions"] != assessment["constraints"]
        or delivery["required_validations"] != offer["requirements"]
    ):
        raise PaymentUnavailableError("Invalid optimization estimates.")

    return {
        "status": "simulated",
        "task_id": task.task_id,
        "order_id": order["order_id"],
        "delivery_id": delivery["delivery_id"],
        "resource_id": task.resource_id,
        "previous_configuration": delivery["previous_configuration"],
        "simulated_configuration": target,
        "required_capacity": required.model_dump(),
        "capacity_validation_passed": True,
        "current_monthly_cost_brl_cents": current,
        "estimated_monthly_cost_brl_cents": estimated,
        "estimated_monthly_savings_brl_cents": savings,
        "estimated_annual_savings_brl_cents": savings * 12,
        "estimated_savings_percentage": round(savings * 100 / current, 2),
        "procedures": delivery["procedures"],
        "restrictions": delivery["restrictions"],
        "required_validations": delivery["required_validations"],
        "rollback_guidance": delivery["rollback_guidance"],
        "transaction_hash": payment["transaction_hash"],
        "infrastructure_modified": False,
        "requires_real_environment_validation": True,
    }
