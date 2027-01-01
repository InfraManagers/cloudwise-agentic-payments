"""Cognito access-token authentication."""

from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWTError

from buyer.core.config import Settings, get_settings
from buyer.models.identity import AuthenticatedUser

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache(maxsize=8)
def get_jwks_client(issuer: str) -> PyJWKClient:
    return PyJWKClient(
        f"{issuer}/.well-known/jwks.json",
        cache_jwk_set=True,
        lifespan=300,
        timeout=5,
    )


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Invalid or missing access token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def authenticate_token(
    token: str,
    settings: Settings,
) -> AuthenticatedUser:
    if not settings.cognito_user_pool_id or not settings.cognito_client_id:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured.",
        )

    issuer = (
        f"https://cognito-idp.{settings.aws_region}.amazonaws.com/{settings.cognito_user_pool_id}"
    )

    try:
        signing_key = get_jwks_client(issuer).get_signing_key_from_jwt(token)

        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=issuer,
            options={
                "verify_aud": False,
                "require": [
                    "exp",
                    "iat",
                    "iss",
                    "sub",
                    "token_use",
                    "client_id",
                ],
            },
        )

    except PyJWKClientConnectionError as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication provider unavailable.",
        ) from exc

    except PyJWTError as exc:
        raise unauthorized() from exc

    if claims.get("token_use") != "access":
        raise unauthorized()

    if claims.get("client_id") != settings.cognito_client_id:
        raise unauthorized()

    subject = claims.get("sub")

    if not isinstance(subject, str) or not subject.strip() or len(subject) > 128:
        raise unauthorized()

    return AuthenticatedUser(user_id=subject)


def require_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedUser:
    if credentials is None:
        raise unauthorized()

    return authenticate_token(credentials.credentials, settings)
