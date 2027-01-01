"""Persisted infrastructure analysis tasks."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from buyer.models.analysis import AnalysisRequest, AnalysisResponse


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    task_id: str
    company_id: str
    user_id: str
    resource_id: str

    request: AnalysisRequest
    analysis: AnalysisResponse

    status: Literal["analyzed"] = "analyzed"

    created_at: str


class TaskCreateRequest(AnalysisRequest):
    resource_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )
