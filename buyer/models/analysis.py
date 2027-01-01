"""Request and response models for infrastructure analysis."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from buyer.models.decision import DecisionResult


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["AWS"] = "AWS"
    category: Literal["hosting"] = "hosting"
    service: Literal["EC2"] = "EC2"
    assessment: dict[str, Any]
    message: str = Field(
        default="Analise minha infraestrutura e recomende melhorias.",
        min_length=1,
        max_length=2000,
    )


class AnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: DecisionResult
    explanation: str
    explanation_source: Literal["bedrock", "deterministic"]
    payment_authorized: Literal[False] = False
    purchase_executed: Literal[False] = False
