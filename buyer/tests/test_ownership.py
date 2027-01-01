"""Company ownership and persistence tests."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

from buyer.models.identity import (
    AuthenticatedUser,
    CompanyRegistration,
)
from buyer.repositories.ownership import (
    CompanyAlreadyExistsError,
    DynamoOwnershipRepository,
    MemoryOwnershipRepository,
    OwnershipUnavailableError,
)
from buyer.services.identity import (
    CompanyNotFoundError,
    IdentityService,
)


def test_company_identity_is_generated_by_backend() -> None:
    service = IdentityService(MemoryOwnershipRepository())
    user = AuthenticatedUser(user_id="user-alpha")

    company = service.register_company(
        user,
        CompanyRegistration(name="Company Alpha"),
    )

    principal = service.resolve_principal(user)

    assert company.company_id
    assert company.owner_user_id == user.user_id
    assert principal.company_id == company.company_id
    assert principal.user_id == user.user_id


def test_users_have_isolated_companies() -> None:
    service = IdentityService(MemoryOwnershipRepository())

    alpha = AuthenticatedUser(user_id="user-alpha")
    beta = AuthenticatedUser(user_id="user-beta")

    first = service.register_company(
        alpha,
        CompanyRegistration(name="Company Alpha"),
    )

    second = service.register_company(
        beta,
        CompanyRegistration(name="Company Beta"),
    )

    assert first.company_id != second.company_id
    assert service.get_company(alpha) == first
    assert service.get_company(beta) == second


def test_unregistered_user_has_no_principal() -> None:
    service = IdentityService(MemoryOwnershipRepository())

    with pytest.raises(CompanyNotFoundError):
        service.resolve_principal(AuthenticatedUser(user_id="unknown-user"))


def test_duplicate_company_is_rejected() -> None:
    service = IdentityService(MemoryOwnershipRepository())
    user = AuthenticatedUser(user_id="user-alpha")
    registration = CompanyRegistration(name="Company Alpha")

    service.register_company(user, registration)

    with pytest.raises(CompanyAlreadyExistsError):
        service.register_company(user, registration)


def test_concurrent_registration_creates_only_one_company() -> None:
    service = IdentityService(MemoryOwnershipRepository())
    user = AuthenticatedUser(user_id="user-alpha")

    def register(index: int) -> bool:
        try:
            service.register_company(
                user,
                CompanyRegistration(name=f"Company {index}"),
            )
        except CompanyAlreadyExistsError:
            return False

        return True

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(register, range(20)))

    assert results.count(True) == 1
    assert results.count(False) == 19


def test_dynamo_registration_uses_conditional_write() -> None:
    table = Mock()
    service = IdentityService(DynamoOwnershipRepository(table))

    company = service.register_company(
        AuthenticatedUser(user_id="user-alpha"),
        CompanyRegistration(name="Company Alpha"),
    )

    table.put_item.assert_called_once_with(
        Item={
            "pk": "USER#user-alpha",
            "sk": "COMPANY",
            "company": company.model_dump(mode="json"),
        },
        ConditionExpression="attribute_not_exists(pk)",
    )


def test_dynamo_conditional_conflict_is_rejected() -> None:
    table = Mock()
    table.put_item.side_effect = ClientError(
        {"Error": {"Code": "ConditionalCheckFailedException"}},
        "PutItem",
    )

    service = IdentityService(DynamoOwnershipRepository(table))

    with pytest.raises(CompanyAlreadyExistsError):
        service.register_company(
            AuthenticatedUser(user_id="user-alpha"),
            CompanyRegistration(name="Company Alpha"),
        )


def test_dynamo_lookup_uses_consistent_read() -> None:
    table = Mock()
    table.get_item.return_value = {}

    repository = DynamoOwnershipRepository(table)

    assert repository.get_company("user-alpha") is None

    table.get_item.assert_called_once_with(
        Key={
            "pk": "USER#user-alpha",
            "sk": "COMPANY",
        },
        ConsistentRead=True,
    )


def test_dynamo_failure_is_not_treated_as_missing_company() -> None:
    table = Mock()
    table.get_item.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException"}},
        "GetItem",
    )

    repository = DynamoOwnershipRepository(table)

    with pytest.raises(OwnershipUnavailableError):
        repository.get_company("user-alpha")


def test_inconsistent_ownership_record_is_rejected() -> None:
    table = Mock()
    table.get_item.return_value = {
        "Item": {
            "company": {
                "company_id": "company-beta",
                "owner_user_id": "user-beta",
                "name": "Company Beta",
                "created_at": "2026-12-31T12:00:00Z",
            }
        }
    }

    repository = DynamoOwnershipRepository(table)

    with pytest.raises(OwnershipUnavailableError):
        repository.get_company("user-alpha")
