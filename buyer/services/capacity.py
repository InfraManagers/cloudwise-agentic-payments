from datetime import datetime
from decimal import ROUND_CEILING, Decimal
from typing import Any

from buyer.models.contracts import validate_contract
from buyer.models.decision import Capacity

SAFETY_MARGIN_PERCENT = 20


class AssessmentError(ValueError):
    """Raised when infrastructure assessment data is inconsistent."""


def required_resource(minimum: int, peak: int | float) -> int:
    adjusted = Decimal(str(peak)) * (Decimal(100 + SAFETY_MARGIN_PERCENT) / Decimal(100))
    rounded = int(adjusted.to_integral_value(rounding=ROUND_CEILING))
    return max(minimum, rounded)


def calculate_required_capacity(
    assessment: dict[str, Any],
) -> Capacity:
    validate_contract("Assessment", assessment)

    current = Capacity.model_validate(assessment["current_configuration"])
    minimum = Capacity.model_validate(assessment["minimum_requirements"])
    utilization = assessment["utilization"]

    period_start = datetime.fromisoformat(utilization["period_start"])
    period_end = datetime.fromisoformat(utilization["period_end"])

    if period_start >= period_end:
        raise AssessmentError("Invalid utilization period.")

    peaks = (
        utilization["peak_vcpu_used"],
        utilization["peak_memory_gib_used"],
        utilization["peak_storage_gib_used"],
    )

    if any(peak < 0 for peak in peaks):
        raise AssessmentError("Utilization cannot be negative.")

    if peaks[0] > current.vcpu or peaks[1] > current.memory_gib or peaks[2] > current.storage_gib:
        raise AssessmentError("Observed utilization exceeds declared current capacity.")

    return Capacity(
        vcpu=required_resource(minimum.vcpu, peaks[0]),
        memory_gib=required_resource(minimum.memory_gib, peaks[1]),
        storage_gib=required_resource(minimum.storage_gib, peaks[2]),
    )
