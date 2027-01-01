"""Task ownership adapter for Seller and Payments."""

from typing import Protocol

from buyer.models.identity import Principal
from buyer.services.tasks import TaskService


class ExternalPrincipal(Protocol):
    @property
    def company_id(self) -> str: ...

    @property
    def user_id(self) -> str: ...


class TaskAccessAdapter:
    def __init__(self, tasks: TaskService) -> None:
        self._tasks = tasks

    def __call__(
        self,
        principal: ExternalPrincipal,
        task_id: str,
    ) -> bool:
        if not principal.company_id.strip() or not principal.user_id.strip() or not task_id.strip():
            return False

        identity = Principal(
            company_id=principal.company_id,
            user_id=principal.user_id,
        )

        return self._tasks.can_access_task(
            identity,
            task_id,
        )
