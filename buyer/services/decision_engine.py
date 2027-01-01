from typing import Any

from buyer.models.contracts import (
    ContractValidationError,
    validate_contract,
)
from buyer.models.decision import (
    Capacity,
    DecisionAction,
    DecisionResult,
    OfferEvaluation,
)
from buyer.services.capacity import (
    AssessmentError,
    calculate_required_capacity,
)


def meets_capacity(
    configuration: Capacity,
    required: Capacity,
) -> bool:
    return (
        configuration.vcpu >= required.vcpu
        and configuration.memory_gib >= required.memory_gib
        and configuration.storage_gib >= required.storage_gib
    )


def evaluate_offer(
    offer: dict[str, Any],
    required: Capacity,
    current_cost: int,
) -> OfferEvaluation:
    validate_contract("Offer", offer)

    configuration = Capacity.model_validate(offer["target_configuration"])
    reasons: list[str] = []

    same_service = (
        offer["provider"] == "AWS" and offer["category"] == "hosting" and offer["service"] == "EC2"
    )

    if not same_service:
        reasons.append("Unsupported provider, category or service.")

    if configuration.vcpu < required.vcpu:
        reasons.append("Insufficient CPU capacity.")

    if configuration.memory_gib < required.memory_gib:
        reasons.append("Insufficient memory capacity.")

    if configuration.storage_gib < required.storage_gib:
        reasons.append("Insufficient storage capacity.")

    compatible = same_service and meets_capacity(configuration, required)

    if not offer["available"]:
        reasons.append("Offer is unavailable.")

    monthly_cost: int = offer["estimated_monthly_cost_brl_cents"]
    savings = current_cost - monthly_cost

    if savings <= 0:
        reasons.append("No positive monthly savings.")

    if compatible and offer["available"] and savings > 0:
        reasons.append("Meets capacity requirements with positive savings.")

    return OfferEvaluation(
        offer_id=offer["offer_id"],
        offer_version=offer["version"],
        target_configuration=configuration,
        technically_compatible=compatible,
        available=offer["available"],
        monthly_cost_brl_cents=monthly_cost,
        monthly_savings_brl_cents=savings,
        annual_savings_brl_cents=savings * 12,
        reasons=tuple(reasons),
    )


def decide(
    assessment: dict[str, Any],
    offers: list[dict[str, Any]],
    *,
    provider: str,
    category: str,
    service: str,
) -> DecisionResult:
    validate_contract("Assessment", assessment)

    current_cost: int = assessment["current_monthly_cost_brl_cents"]

    if (provider, category, service) != ("AWS", "hosting", "EC2"):
        return DecisionResult(
            action=DecisionAction.INSUFFICIENT_DATA,
            current_monthly_cost_brl_cents=current_cost,
            reasons=("Infrastructure outside supported MVP scope.",),
        )

    try:
        required = calculate_required_capacity(assessment)
    except AssessmentError:
        return DecisionResult(
            action=DecisionAction.INSUFFICIENT_DATA,
            current_monthly_cost_brl_cents=current_cost,
            reasons=("Infrastructure assessment is inconsistent.",),
        )

    current = Capacity.model_validate(assessment["current_configuration"])

    evaluations: list[OfferEvaluation] = []
    seen: set[tuple[str, int]] = set()

    for offer in offers:
        try:
            evaluation = evaluate_offer(offer, required, current_cost)
        except ContractValidationError:
            return DecisionResult(
                action=DecisionAction.INSUFFICIENT_DATA,
                required_capacity=required,
                current_monthly_cost_brl_cents=current_cost,
                reasons=("Catalog contains an invalid offer.",),
            )

        key = (
            evaluation.offer_id,
            evaluation.offer_version,
        )

        if key in seen:
            return DecisionResult(
                action=DecisionAction.INSUFFICIENT_DATA,
                required_capacity=required,
                current_monthly_cost_brl_cents=current_cost,
                reasons=("Catalog contains duplicate offer identities.",),
            )

        seen.add(key)
        evaluations.append(evaluation)

    eligible = [
        item
        for item in evaluations
        if item.technically_compatible and item.available and item.monthly_savings_brl_cents > 0
    ]

    if eligible:
        selected = min(
            eligible,
            key=lambda item: (
                item.monthly_cost_brl_cents,
                item.offer_id,
                -item.offer_version,
            ),
        )

        return DecisionResult(
            action=DecisionAction.OPTIMIZE,
            required_capacity=required,
            current_monthly_cost_brl_cents=current_cost,
            recommended_offer_id=selected.offer_id,
            recommended_offer_version=selected.offer_version,
            monthly_savings_brl_cents=(selected.monthly_savings_brl_cents),
            annual_savings_brl_cents=(selected.annual_savings_brl_cents),
            evaluations=tuple(evaluations),
            reasons=(
                "Lowest-cost available offer meeting capacity requirements.",
                "Savings are estimated gross infrastructure savings.",
                "Technical constraints require independent validation.",
                "Financial authorization is required before purchase.",
            ),
        )

    if meets_capacity(current, required):
        return DecisionResult(
            action=DecisionAction.MAINTAIN,
            required_capacity=required,
            current_monthly_cost_brl_cents=current_cost,
            evaluations=tuple(evaluations),
            reasons=(
                "Current configuration meets capacity requirements.",
                "No available compatible offer provides positive savings.",
            ),
        )

    return DecisionResult(
        action=DecisionAction.NO_COMPATIBLE_OFFER,
        required_capacity=required,
        current_monthly_cost_brl_cents=current_cost,
        evaluations=tuple(evaluations),
        reasons=(
            "Current capacity does not meet calculated requirements.",
            "No available compatible cost-saving offer was found.",
            "Manual capacity review is required.",
        ),
    )
