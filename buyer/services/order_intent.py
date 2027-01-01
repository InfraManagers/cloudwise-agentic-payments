"""Build purchase requests exclusively from persisted decisions."""

from copy import deepcopy
from typing import Any

from buyer.models.contracts import validate_contract
from buyer.models.decision import DecisionAction
from buyer.models.identity import Principal
from buyer.models.task import Task
from buyer.services.tasks import TaskService


class PurchaseNotAllowedError(RuntimeError):
    pass


class OrderIntentService:
    def __init__(self, tasks: TaskService) -> None:
        self._tasks = tasks

    def build(
        self,
        principal: Principal,
        task_id: str,
    ) -> tuple[dict[str, Any], str]:
        task = self._tasks.get(principal, task_id)

        return self._build_from_task(task)

    @staticmethod
    def _build_from_task(
        task: Task,
    ) -> tuple[dict[str, Any], str]:
        decision = task.analysis.decision

        if decision.action != DecisionAction.OPTIMIZE:
            raise PurchaseNotAllowedError("Task does not recommend a purchase.")

        if (
            not decision.recommended_offer_id
            or decision.recommended_offer_version is None
            or decision.monthly_savings_brl_cents <= 0
        ):
            raise PurchaseNotAllowedError("Task has no eligible purchase recommendation.")

        matching = [
            evaluation
            for evaluation in decision.evaluations
            if (
                evaluation.offer_id == decision.recommended_offer_id
                and evaluation.offer_version == decision.recommended_offer_version
            )
        ]

        if len(matching) != 1:
            raise PurchaseNotAllowedError("Recommendation is inconsistent.")

        evaluation = matching[0]

        if (
            not evaluation.technically_compatible
            or not evaluation.available
            or evaluation.monthly_savings_brl_cents <= 0
            or evaluation.monthly_savings_brl_cents != decision.monthly_savings_brl_cents
        ):
            raise PurchaseNotAllowedError("Recommended offer is not eligible.")

        payload = {
            "task_id": task.task_id,
            "offer_id": decision.recommended_offer_id,
            "offer_version": decision.recommended_offer_version,
            "resource_id": task.resource_id,
            "assessment": deepcopy(task.request.assessment),
        }

        validate_contract("OrderRequest", payload)

        idempotency_key = f"cloudwise-order:{task.task_id}"

        return payload, idempotency_key
