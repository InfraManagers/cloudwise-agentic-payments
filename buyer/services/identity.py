"""Authenticated company registration and identity resolution."""

from datetime import UTC, datetime
from uuid import uuid4

from buyer.models.identity import (
    AuthenticatedUser,
    Company,
    CompanyRegistration,
    Principal,
)
from buyer.repositories.ownership import OwnershipRepository


class CompanyNotFoundError(RuntimeError):
    pass


class IdentityService:
    def __init__(self, repository: OwnershipRepository) -> None:
        self._repository = repository

    def get_company(self, user: AuthenticatedUser) -> Company:
        company = self._repository.get_company(user.user_id)

        if company is None or company.owner_user_id != user.user_id:
            raise CompanyNotFoundError()

        return company

    def register_company(
        self,
        user: AuthenticatedUser,
        registration: CompanyRegistration,
    ) -> Company:
        company = Company(
            company_id=str(uuid4()),
            owner_user_id=user.user_id,
            name=registration.name,
            created_at=datetime.now(UTC).isoformat(),
        )

        return self._repository.create_company(company)

    def resolve_principal(
        self,
        user: AuthenticatedUser,
    ) -> Principal:
        company = self.get_company(user)

        return Principal(
            company_id=company.company_id,
            user_id=user.user_id,
        )
