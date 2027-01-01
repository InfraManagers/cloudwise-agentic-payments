"""AWS AgentCore Runtime invocation adapter."""

from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError

from buyer.core.config import Settings
from buyer.models.analysis import AnalysisRequest, AnalysisResponse


class AgentCoreUnavailableError(RuntimeError):
    """The remote analysis runtime is unavailable."""


class AgentCoreClient:
    def __init__(self, settings: Settings) -> None:
        self.runtime_arn = settings.agentcore_runtime_arn
        self.client = boto3.client(
            "bedrock-agentcore",
            region_name=settings.aws_region,
            config=Config(
                connect_timeout=5,
                read_timeout=120,
                retries={"total_max_attempts": 1},
            ),
        )

    def analyze(self, request: AnalysisRequest) -> AnalysisResponse:
        try:
            response = self.client.invoke_agent_runtime(
                agentRuntimeArn=self.runtime_arn,
                runtimeSessionId=str(uuid4()),
                payload=request.model_dump_json().encode("utf-8"),
                contentType="application/json",
                accept="application/json",
            )

            stream = response["response"]

            try:
                payload = stream.read()
            finally:
                stream.close()

            return AnalysisResponse.model_validate_json(payload)

        except (
            BotoCoreError,
            ClientError,
            ValidationError,
            KeyError,
            OSError,
        ) as exc:
            raise AgentCoreUnavailableError("Remote analysis runtime unavailable.") from exc
