"""Cognito access-token authentication tests."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from buyer.core.auth import authenticate_token, require_user
from buyer.core.config import Settings

ISSUER = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_test"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        cognito_user_pool_id="us-east-1_test",
        cognito_client_id="cloudwise-test-client",
    )


@pytest.fixture
def signing_key(monkeypatch: pytest.MonkeyPatch) -> rsa.RSAPrivateKey:
    key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    client = Mock()
    client.get_signing_key_from_jwt.return_value = SimpleNamespace(key=key.public_key())

    monkeypatch.setattr(
        "buyer.core.auth.get_jwks_client",
        lambda issuer: client,
    )

    return key


def make_token(
    key: rsa.RSAPrivateKey,
    **changes: object,
) -> str:
    now = datetime.now(UTC)

    claims = {
        "sub": "user-alpha",
        "iss": ISSUER,
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "token_use": "access",
        "client_id": "cloudwise-test-client",
    }

    claims.update(changes)

    return jwt.encode(
        claims,
        key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )


def test_valid_access_token(
    settings: Settings,
    signing_key: rsa.RSAPrivateKey,
) -> None:
    user = authenticate_token(make_token(signing_key), settings)

    assert user.user_id == "user-alpha"


@pytest.mark.parametrize(
    "changes",
    [
        {"token_use": "id"},
        {"client_id": "another-client"},
        {"iss": "https://invalid.example.com"},
        {"sub": ""},
        {"sub": " "},
        {"sub": 123},
        {"exp": 1},
        {"iat": 4102444800},
    ],
)
def test_invalid_claims_are_rejected(
    settings: Settings,
    signing_key: rsa.RSAPrivateKey,
    changes: dict[str, object],
) -> None:
    token = make_token(signing_key, **changes)

    with pytest.raises(HTTPException) as error:
        authenticate_token(token, settings)

    assert error.value.status_code == 401


def test_invalid_signature(
    settings: Settings,
    signing_key: rsa.RSAPrivateKey,
) -> None:
    attacker_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    token = make_token(attacker_key)

    with pytest.raises(HTTPException) as error:
        authenticate_token(token, settings)

    assert error.value.status_code == 401


def test_missing_token(settings: Settings) -> None:
    with pytest.raises(HTTPException) as error:
        require_user(None, settings)

    assert error.value.status_code == 401


def test_unconfigured_authentication() -> None:
    settings = Settings(
        cognito_user_pool_id="",
        cognito_client_id="",
    )

    with pytest.raises(HTTPException) as error:
        authenticate_token("invalid-token", settings)

    assert error.value.status_code == 503
