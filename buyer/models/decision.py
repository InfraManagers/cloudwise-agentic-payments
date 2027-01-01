from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class DecisionAction(StrEnum):
    OPTIMIZE = "optimize"
    MAINTAIN = "maintain"
    NO_COMPATIBLE_OFFER = "no_compatible_offer"
    INSUFFICIENT_DATA = "insufficient_data"


class Capacity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    vcpu: int = Field(gt=0)
    memory_gib: int = Field(gt=0)
    storage_gib: int = Field(gt=0)


class OfferEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    offer_id: str
    offer_version: int
    target_configuration: Capacity
    technically_compatible: bool
    available: bool
    monthly_cost_brl_cents: int = Field(ge=0)
    monthly_savings_brl_cents: int
    annual_savings_brl_cents: int
    reasons: tuple[str, ...]


class DecisionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: DecisionAction
    required_capacity: Capacity | None = None
    current_monthly_cost_brl_cents: int = Field(ge=0)
    recommended_offer_id: str | None = None
    recommended_offer_version: int | None = None
    monthly_savings_brl_cents: int = Field(default=0, ge=0)
    annual_savings_brl_cents: int = Field(default=0, ge=0)
    evaluations: tuple[OfferEvaluation, ...] = ()
    reasons: tuple[str, ...]
    requires_technical_validation: bool = True
    payment_authorized: bool = False
