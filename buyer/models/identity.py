"""Authenticated identity and company ownership models."""

from pydantic import BaseModel, ConfigDict, Field


class AuthenticatedUser(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: str = Field(min_length=1, max_length=128)


class CompanyRegistration(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: str = Field(min_length=2, max_length=120)


class Company(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    company_id: str
    owner_user_id: str
    name: str
    created_at: str


class Principal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    company_id: str
    user_id: str
