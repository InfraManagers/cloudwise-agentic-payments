"""Authenticated infrastructure task management."""

from datetime import UTC, datetime
from uuid import uuid4

from buyer.models.analysis import AnalysisRequest, AnalysisResponse
from buyer.models.identity import Principal
from buyer.models.task import Task
from buyer.repositories.tasks import TaskRepository


class TaskNotFoundError(RuntimeError):
    pass


class TaskService:
    def __init__(self, repository: TaskRepository) -> None:
        self._repository = repository

    def create(
        self,
        principal: Principal,
        resource_id: str,
        request: AnalysisRequest,
        analysis: AnalysisResponse,
    ) -> Task:
        task = Task(
            task_id=str(uuid4()),
            company_id=principal.company_id,
            user_id=principal.user_id,
            resource_id=resource_id,
            request=request,
            analysis=analysis,
            created_at=datetime.now(UTC).isoformat(),
        )

        return self._repository.create(task)

    def get(
        self,
        principal: Principal,
        task_id: str,
    ) -> Task:
        task = self._repository.get(principal, task_id)

        if task is None:
            raise TaskNotFoundError()

        return task

    def can_access_task(
        self,
        principal: Principal,
        task_id: str,
    ) -> bool:
        return (
            self._repository.get(
                principal,
                task_id,
            )
            is not None
        )
