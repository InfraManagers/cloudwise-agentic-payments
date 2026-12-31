"""Request-scoped tools for infrastructure optimization."""

from copy import deepcopy
from typing import Any

from strands import tool

from buyer.adapters.seller_client import SellerClient
from buyer.models.decision import DecisionResult
from buyer.services.decision_engine import decide


class OptimizationTools:
    def __init__(
        self,
        seller: SellerClient,
        assessment: dict[str, Any],
        provider: str = "AWS",
        category: str = "hosting",
        service: str = "EC2",
    ) -> None:
        self._seller = seller
        self._assessment = deepcopy(assessment)
        self._provider = provider
        self._category = category
        self._service = service
        self._decision: DecisionResult | None = None
        self.tool_called = False

    @property
    def decision(self) -> DecisionResult | None:
        return self._decision

    def evaluate(self) -> DecisionResult:
        if self._decision is None:
            offers = self._seller.list_offers()

            self._decision = decide(
                self._assessment,
                offers,
                provider=self._provider,
                category=self._category,
                service=self._service,
            )

        return self._decision

    def build_tools(self) -> list[Any]:
        @tool
        def evaluate_infrastructure() -> dict[str, Any]:
            """Evaluate the supplied infrastructure against the Seller catalog.

            Returns the deterministic recommendation, required capacity,
            offer evaluations and estimated savings. Does not authorize
            purchases, execute payments or modify AWS resources.
            """
            result = self.evaluate()
            self.tool_called = True
            return result.model_dump(mode="json")

        return [evaluate_infrastructure]
