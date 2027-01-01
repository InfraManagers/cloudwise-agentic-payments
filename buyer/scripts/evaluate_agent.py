"""Evaluate CloudWise using real Bedrock and the local Seller."""

import json
from copy import deepcopy
from pathlib import Path

from buyer.core.config import get_settings
from buyer.models.analysis import AnalysisRequest
from buyer.models.decision import DecisionAction
from buyer.services.analysis import AnalysisService

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    settings = get_settings()
    service = AnalysisService(settings)

    payload = json.loads(
        (ROOT / "contracts/examples/order-request.json").read_text(encoding="utf-8-sig")
    )

    scenarios = [
        ("optimization", 13, DecisionAction.OPTIMIZE),
        ("maintain", 18, DecisionAction.MAINTAIN),
    ]

    print(f"Model: {settings.bedrock_model_id}")
    print(f"Region: {settings.aws_region}")
    print(f"Seller: {settings.seller_api_url}")
    print("Infrastructure data: SIMULATED")
    print("Payments: DISABLED")

    for name, peak_memory, expected_action in scenarios:
        assessment = deepcopy(payload["assessment"])
        assessment["utilization"]["peak_memory_gib_used"] = peak_memory

        request = AnalysisRequest(
            assessment=assessment,
            message=(
                "Analise minha infraestrutura EC2, compare as ofertas "
                "disponiveis e explique a melhor decisao."
            ),
        )

        result = service.analyze(request)

        print(f"\n=== Scenario: {name} ===")
        print(f"Peak memory: {peak_memory} GiB")
        print(result.model_dump_json(indent=2))

        if result.decision.action != expected_action:
            raise RuntimeError("Unexpected deterministic decision.")

        if result.explanation_source != "bedrock":
            raise RuntimeError("Real Bedrock evaluation was not confirmed.")

        if result.payment_authorized or result.purchase_executed:
            raise RuntimeError("Unexpected financial operation.")

        print("Scenario: PASSED")

    print("\nAll real-model evaluation scenarios passed.")


if __name__ == "__main__":
    main()
