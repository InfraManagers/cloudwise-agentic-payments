"""CloudWise Strands agent backed by Amazon Bedrock."""

from strands import Agent
from strands.models import BedrockModel

from buyer.agent.prompts import SYSTEM_PROMPT
from buyer.core.config import Settings
from buyer.tools.optimization_tools import OptimizationTools


def create_optimization_agent(
    settings: Settings,
    tools: OptimizationTools,
) -> Agent:
    model = BedrockModel(
        model_id=settings.bedrock_model_id,
        region_name=settings.aws_region,
        temperature=0.0,
        max_tokens=4096,
    )

    return Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=tools.build_tools(),
        callback_handler=None,
    )
