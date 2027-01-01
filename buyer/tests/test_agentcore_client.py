"""Tests for the remote AgentCore analysis adapter."""

from io import BytesIO
from unittest.mock import patch

import pytest
from botocore.exceptions import ClientError

from buyer.adapters.agentcore_client import (
    AgentCoreClient,
    AgentCoreUnavailableError,
)
from buyer.core.config import Settings
from buyer.models.analysis import AnalysisRequest, AnalysisResponse


@pytest.fixture
def settings() -> Settings:
    return Settings(
        agentcore_runtime_arn=(
            "arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/cloudwise-test"
        ),
    )


@pytest.fixture
def request_payload() -> AnalysisRequest:
    return AnalysisRequest(assessment={})


def test_invokes_runtime(settings: Settings, request_payload: AnalysisRequest) -> None:
    with patch("buyer.adapters.agentcore_client.boto3.client") as factory:
        stream = BytesIO(b'{"test": true}')
        client = factory.return_value
        client.invoke_agent_runtime.return_value = {
            "response": stream,
        }

        with patch.object(
            AnalysisResponse,
            "model_validate_json",
        ) as validate:
            adapter = AgentCoreClient(settings)
            result = adapter.analyze(request_payload)

            assert result is validate.return_value
            validate.assert_called_once_with(b'{"test": true}')

        arguments = client.invoke_agent_runtime.call_args.kwargs

        assert arguments["agentRuntimeArn"] == settings.agentcore_runtime_arn
        assert arguments["payload"] == request_payload.model_dump_json().encode()
        assert arguments["contentType"] == "application/json"
        assert arguments["accept"] == "application/json"
        assert len(arguments["runtimeSessionId"]) == 36
        assert stream.closed


def test_rejects_invalid_response(settings: Settings, request_payload: AnalysisRequest) -> None:
    with patch("buyer.adapters.agentcore_client.boto3.client") as factory:
        stream = BytesIO(b'{"invalid": true}')
        factory.return_value.invoke_agent_runtime.return_value = {
            "response": stream,
        }

        with pytest.raises(AgentCoreUnavailableError):
            AgentCoreClient(settings).analyze(request_payload)

        assert stream.closed


def test_handles_aws_failure_without_retry(
    settings: Settings, request_payload: AnalysisRequest
) -> None:
    with patch("buyer.adapters.agentcore_client.boto3.client") as factory:
        client = factory.return_value
        client.invoke_agent_runtime.side_effect = ClientError(
            {
                "Error": {
                    "Code": "AccessDeniedException",
                    "Message": "Denied",
                },
            },
            "InvokeAgentRuntime",
        )

        with pytest.raises(AgentCoreUnavailableError):
            AgentCoreClient(settings).analyze(request_payload)

        client.invoke_agent_runtime.assert_called_once()


def test_handles_missing_response(settings: Settings, request_payload: AnalysisRequest) -> None:
    with patch("buyer.adapters.agentcore_client.boto3.client") as factory:
        factory.return_value.invoke_agent_runtime.return_value = {}

        with pytest.raises(AgentCoreUnavailableError):
            AgentCoreClient(settings).analyze(request_payload)


def test_handles_stream_failure(settings: Settings, request_payload: AnalysisRequest) -> None:
    with patch("buyer.adapters.agentcore_client.boto3.client") as factory:
        stream = factory.return_value.invoke_agent_runtime.return_value
        response = stream
        response.__getitem__.return_value.read.side_effect = OSError("Stream unavailable")

        with pytest.raises(AgentCoreUnavailableError):
            AgentCoreClient(settings).analyze(request_payload)

        response.__getitem__.return_value.close.assert_called_once()
