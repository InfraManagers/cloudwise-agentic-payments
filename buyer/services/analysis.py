"""Orchestrate infrastructure analysis without financial side effects."""

import json
import logging

from buyer.adapters.seller_client import SellerClient
from buyer.agent.optimization_agent import create_optimization_agent
from buyer.core.config import Settings
from buyer.models.analysis import AnalysisRequest, AnalysisResponse
from buyer.models.contracts import validate_contract
from buyer.models.decision import DecisionAction, DecisionResult
from buyer.tools.optimization_tools import OptimizationTools

logger = logging.getLogger(__name__)


def deterministic_explanation(decision: DecisionResult) -> str:
    if decision.action == DecisionAction.OPTIMIZE:
        savings = decision.monthly_savings_brl_cents
        annual = decision.annual_savings_brl_cents

        return (
            f"Oferta recomendada: {decision.recommended_offer_id}. "
            f"Economia mensal estimada: R$ {savings // 100},"
            f"{savings % 100:02d}. "
            f"Economia anual estimada: R$ {annual // 100},"
            f"{annual % 100:02d}. "
            "A recomendacao exige validacao tecnica independente. "
            "Nenhuma compra ou pagamento foi realizado."
        )

    messages = {
        DecisionAction.MAINTAIN: ("Recomendamos manter a configuracao atual."),
        DecisionAction.NO_COMPATIBLE_OFFER: (
            "Nenhuma oferta elegivel foi encontrada. A capacidade precisa de revisao tecnica."
        ),
        DecisionAction.INSUFFICIENT_DATA: ("Os dados sao insuficientes ou inconsistentes."),
    }

    return messages[decision.action] + " Nenhuma compra ou pagamento foi realizado."


class AnalysisService:
    def __init__(
        self,
        settings: Settings,
        seller: SellerClient | None = None,
    ) -> None:
        self.settings = settings
        self.seller = seller or SellerClient(
            base_url=str(settings.seller_api_url),
            timeout=settings.request_timeout_seconds,
        )

    def analyze(self, request: AnalysisRequest) -> AnalysisResponse:
        validate_contract("Assessment", request.assessment)

        tools = OptimizationTools(
            seller=self.seller,
            assessment=request.assessment,
            provider=request.provider,
            category=request.category,
            service=request.service,
        )

        decision = tools.evaluate()
        explanation = deterministic_explanation(decision)

        if decision.action == DecisionAction.INSUFFICIENT_DATA:
            return AnalysisResponse(
                decision=decision,
                explanation=explanation,
                explanation_source="deterministic",
            )

        prompt = json.dumps(
            {
                "user_message": request.message,
                "assessment": request.assessment,
                "instruction": ("Call evaluate_infrastructure and explain its result."),
            },
            ensure_ascii=False,
        )

        try:
            agent = create_optimization_agent(self.settings, tools)
            agent_result = agent(prompt)
            candidate = str(agent_result).strip()

            if candidate and tools.tool_called:
                return AnalysisResponse(
                    decision=decision,
                    explanation=candidate,
                    explanation_source="bedrock",
                )

        except Exception as exc:
            logger.warning(
                "Agent explanation unavailable: %s",
                type(exc).__name__,
            )

        return AnalysisResponse(
            decision=decision,
            explanation=explanation,
            explanation_source="deterministic",
        )
