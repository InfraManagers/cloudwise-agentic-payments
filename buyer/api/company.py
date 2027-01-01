"""Authenticated company registration API."""

from typing import Annotated

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException

from buyer.core.auth import require_user
from buyer.core.config import Settings, get_settings
from buyer.models.identity import (
    AuthenticatedUser,
    Company,
    CompanyRegistration,
    Principal,
)
from buyer.repositories.ownership import (
    CompanyAlreadyExistsError,
    DynamoOwnershipRepository,
    OwnershipUnavailableError,
)
from buyer.services.identity import (
    CompanyNotFoundError,
    IdentityService,
)

router = APIRouter(prefix="/company", tags=["Company"])


def get_identity_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdentityService:
    try:
        repository = DynamoOwnershipRepository.from_settings(settings)
    except (
        OwnershipUnavailableError,
        BotoCoreError,
        ClientError,
    ) as exc:
        raise HTTPException(
            status_code=503,
            detail="Ownership storage unavailable.",
        ) from exc

    return IdentityService(repository)


def require_company(
    user: Annotated[AuthenticatedUser, Depends(require_user)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> Company:
    try:
        return service.get_company(user)
    except CompanyNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Company not registered.",
        ) from exc
    except OwnershipUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Ownership storage unavailable.",
        ) from exc


def require_principal(
    company: Annotated[Company, Depends(require_company)],
) -> Principal:
    return Principal(
        company_id=company.company_id,
        user_id=company.owner_user_id,
    )


@router.get("", response_model=Company)
def get_company(
    company: Annotated[Company, Depends(require_company)],
) -> Company:
    return company


@router.post("", response_model=Company, status_code=201)
def register_company(
    payload: CompanyRegistration,
    user: Annotated[AuthenticatedUser, Depends(require_user)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> Company:
    try:
        return service.register_company(user, payload)
    except CompanyAlreadyExistsError as exc:
        raise HTTPException(
            status_code=409,
            detail="User already owns a company.",
        ) from exc
    except OwnershipUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="Ownership storage unavailable.",
        ) from exc
