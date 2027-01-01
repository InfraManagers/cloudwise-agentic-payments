"""Select the configured analysis execution environment."""

from typing import Protocol

from buyer.adapters.agentcore_client import (
    AgentCoreClient,
    AgentCoreUnavailableError,
)
from buyer.core.config import Settings
from buyer.models.analysis import AnalysisRequest, AnalysisResponse
from buyer.services.analysis import AnalysisService


class AnalysisProvider(Protocol):
    def analyze(self, request: AnalysisRequest) -> AnalysisResponse: ...


def create_analysis_provider(settings: Settings) -> AnalysisProvider:
    if settings.agentcore_runtime_arn:
        return AgentCoreClient(settings)

    if settings.app_env == "production":
        raise AgentCoreUnavailableError("AgentCore Runtime is not configured.")

    return AnalysisService(settings)
