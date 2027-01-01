"""Company ownership persistence."""

from threading import Lock
from typing import Any, Protocol

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from buyer.core.config import Settings
from buyer.models.identity import Company


class OwnershipUnavailableError(RuntimeError):
    pass


class CompanyAlreadyExistsError(RuntimeError):
    pass


class OwnershipRepository(Protocol):
    def get_company(self, user_id: str) -> Company | None: ...

    def create_company(self, company: Company) -> Company: ...


class MemoryOwnershipRepository:
    def __init__(self) -> None:
        self._companies: dict[str, Company] = {}
        self._lock = Lock()

    def get_company(self, user_id: str) -> Company | None:
        with self._lock:
            return self._companies.get(user_id)

    def create_company(self, company: Company) -> Company:
        with self._lock:
            if company.owner_user_id in self._companies:
                raise CompanyAlreadyExistsError()

            self._companies[company.owner_user_id] = company
            return company


class DynamoOwnershipRepository:
    def __init__(self, table: Any) -> None:
        self._table = table

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
    ) -> "DynamoOwnershipRepository":
        endpoint = settings.dynamodb_endpoint_url or None

        if settings.app_env == "production" and endpoint:
            raise OwnershipUnavailableError("Custom DynamoDB endpoints are disabled in production.")

        resource = boto3.resource(
            "dynamodb",
            region_name=settings.aws_region,
            endpoint_url=endpoint,
        )

        return cls(resource.Table(settings.ownership_table_name))

    @staticmethod
    def _key(user_id: str) -> dict[str, str]:
        return {
            "pk": f"USER#{user_id}",
            "sk": "COMPANY",
        }

    def get_company(self, user_id: str) -> Company | None:
        try:
            response = self._table.get_item(
                Key=self._key(user_id),
                ConsistentRead=True,
            )
        except (ClientError, BotoCoreError) as exc:
            raise OwnershipUnavailableError() from exc

        item = response.get("Item")

        if item is None:
            return None

        company = Company.model_validate(item["company"])

        if company.owner_user_id != user_id:
            raise OwnershipUnavailableError("Invalid company ownership record.")

        return company

    def create_company(self, company: Company) -> Company:
        item = {
            **self._key(company.owner_user_id),
            "company": company.model_dump(mode="json"),
        }

        try:
            self._table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(pk)",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise CompanyAlreadyExistsError() from exc

            raise OwnershipUnavailableError() from exc

        except BotoCoreError as exc:
            raise OwnershipUnavailableError() from exc

        return company
