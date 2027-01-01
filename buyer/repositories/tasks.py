"""Company-scoped task persistence."""

from threading import Lock
from typing import Any, Protocol

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError

from buyer.core.config import Settings
from buyer.models.identity import Principal
from buyer.models.task import Task

MAX_TASK_BYTES = 350 * 1024


class TaskTooLargeError(ValueError):
    pass


class TaskUnavailableError(RuntimeError):
    pass


class TaskConflictError(RuntimeError):
    pass


class TaskRepository(Protocol):
    def create(self, task: Task) -> Task: ...

    def get(
        self,
        principal: Principal,
        task_id: str,
    ) -> Task | None: ...


def belongs_to(
    task: Task,
    principal: Principal,
    task_id: str,
) -> bool:
    return (
        task.company_id == principal.company_id
        and task.user_id == principal.user_id
        and task.task_id == task_id
    )


class MemoryTaskRepository:
    def __init__(self) -> None:
        self._tasks: dict[tuple[str, str], Task] = {}
        self._lock = Lock()

    def create(self, task: Task) -> Task:
        key = (task.company_id, task.task_id)

        with self._lock:
            if key in self._tasks:
                raise TaskConflictError()

            self._tasks[key] = task.model_copy(deep=True)

        return task

    def get(
        self,
        principal: Principal,
        task_id: str,
    ) -> Task | None:
        with self._lock:
            task = self._tasks.get((principal.company_id, task_id))

            if task is None:
                return None

            if not belongs_to(task, principal, task_id):
                return None

            return task.model_copy(deep=True)


class DynamoTaskRepository:
    def __init__(self, table: Any) -> None:
        self._table = table

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
    ) -> "DynamoTaskRepository":
        endpoint = settings.dynamodb_endpoint_url or None

        if settings.app_env == "production" and endpoint:
            raise TaskUnavailableError("Custom DynamoDB endpoints are disabled in production.")

        resource = boto3.resource(
            "dynamodb",
            region_name=settings.aws_region,
            endpoint_url=endpoint,
        )

        return cls(resource.Table(settings.ownership_table_name))

    @staticmethod
    def _key(
        company_id: str,
        task_id: str,
    ) -> dict[str, str]:
        return {
            "pk": f"COMPANY#{company_id}",
            "sk": f"TASK#{task_id}",
        }

    def create(self, task: Task) -> Task:
        task_json = task.model_dump_json()
        if len(task_json.encode("utf-8")) > MAX_TASK_BYTES:
            raise TaskTooLargeError()

        item = {
            **self._key(task.company_id, task.task_id),
            "task_json": task_json,
        }

        try:
            self._table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(pk)",
            )

        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise TaskConflictError() from exc

            raise TaskUnavailableError() from exc

        except BotoCoreError as exc:
            raise TaskUnavailableError() from exc

        return task

    def get(
        self,
        principal: Principal,
        task_id: str,
    ) -> Task | None:
        try:
            response = self._table.get_item(
                Key=self._key(
                    principal.company_id,
                    task_id,
                ),
                ConsistentRead=True,
            )

        except (ClientError, BotoCoreError) as exc:
            raise TaskUnavailableError() from exc

        item = response.get("Item")

        if item is None:
            return None

        try:
            task = Task.model_validate_json(item["task_json"])
        except (ValidationError, KeyError, TypeError) as exc:
            raise TaskUnavailableError() from exc

        if not belongs_to(task, principal, task_id):
            return None

        return task
