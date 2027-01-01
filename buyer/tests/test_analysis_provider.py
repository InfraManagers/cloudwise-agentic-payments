"""Tests for local and remote analysis provider selection."""

from typing import Literal
from unittest.mock import patch

import pytest

from buyer.adapters.agentcore_client import AgentCoreUnavailableError
from buyer.core.config import Settings
from buyer.services.analysis import AnalysisService
from buyer.services.analysis_provider import create_analysis_provider


@pytest.mark.parametrize("environment", ["development", "test"])
def test_local_execution_without_runtime(environment: Literal["development", "test"]) -> None:
    settings = Settings(
        app_env=environment,
        agentcore_runtime_arn="",
    )

    assert isinstance(
        create_analysis_provider(settings),
        AnalysisService,
    )


def test_production_requires_remote_runtime() -> None:
    settings = Settings(
        app_env="production",
        agentcore_runtime_arn="",
    )

    with pytest.raises(AgentCoreUnavailableError):
        create_analysis_provider(settings)


def test_selects_remote_runtime() -> None:
    settings = Settings(
        app_env="production",
        agentcore_runtime_arn="arn:test:runtime",
    )

    with patch("buyer.services.analysis_provider.AgentCoreClient") as client:
        result = create_analysis_provider(settings)

        client.assert_called_once_with(settings)
        assert result is client.return_value
