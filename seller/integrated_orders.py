"""Connect Seller orders to authenticated and persisted Buyer decisions."""

from buyer.models.identity import Principal as BuyerPrincipal
from buyer.repositories.tasks import TaskUnavailableError
from buyer.services.order_intent import (
    OrderIntentService,
    PurchaseNotAllowedError,
)
from buyer.services.tasks import TaskNotFoundError
from seller.orders import OrderError, OrderService


class IntegratedOrderService(OrderService):
    def __init__(
        self,
        offers,
        can_access_task,
        repository,
        order_intents: OrderIntentService,
    ):
        super().__init__(
            offers=offers,
            can_access_task=can_access_task,
            repository=repository,
        )
        self._order_intents = order_intents
        self._task_access = can_access_task

    def create(self, principal, payload, idempotency_key):
        task_id = payload.get("task_id")

        if not isinstance(task_id, str) or not task_id.strip():
            raise OrderError(422, "Invalid task identifier.")

        identity = BuyerPrincipal(
            company_id=principal.company_id,
            user_id=principal.user_id,
        )

        try:
            expected_payload, expected_key = (
                self._order_intents.build(identity, task_id)
            )
        except TaskNotFoundError:
            raise OrderError(404, "Task not found.") from None
        except TaskUnavailableError:
            raise OrderError(503, "Task storage unavailable.") from None
        except PurchaseNotAllowedError:
            raise OrderError(403, "Purchase not allowed.") from None

        if payload != expected_payload:
            raise OrderError(
                403, "Order differs from persisted recommendation."
            )

        if idempotency_key != expected_key:
            raise OrderError(409, "Invalid order idempotency key.")

        try:
            return super().create(
                principal,
                expected_payload,
                expected_key,
            )
        except TaskUnavailableError:
            raise OrderError(503, "Task storage unavailable.") from None

    def get(self, principal, order_id):
        order = super().get(principal, order_id)

        if order["user_id"] != principal.user_id:
            raise OrderError(404, "Order not found.")

        try:
            allowed = self._task_access(
                principal, order["task_id"]
            )
        except TaskUnavailableError:
            raise OrderError(503, "Task storage unavailable.") from None

        if not allowed:
            raise OrderError(404, "Order not found.")

        return order
