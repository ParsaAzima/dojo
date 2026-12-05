from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.security import (
    ALGORITHM,
    TokenError,
    create_access_token,
    decode_access_token,
)


def _payload() -> dict:
    now = datetime.now(UTC)
    return {
        "sub": "1",
        "type": "access",
        "ver": 0,
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }


def test_new_tokens_use_the_current_key_id() -> None:
    token = create_access_token("1")
    header = jwt.get_unverified_header(token)
    assert header["kid"] == settings.jwt_key_id
    assert decode_access_token(token)["sub"] == "1"


def test_previous_key_verifies_old_tokens(monkeypatch) -> None:
    old_secret = "old-secret-value-that-is-32-bytes-long"
    monkeypatch.setattr(settings, "jwt_previous_keys", {"old-key": old_secret})
    legacy = jwt.encode(
        _payload(), old_secret, algorithm=ALGORITHM, headers={"kid": "old-key"}
    )

    assert decode_access_token(legacy)["sub"] == "1"

    # Newly issued tokens still use the active key, not the retired one.
    fresh = create_access_token("1")
    assert jwt.get_unverified_header(fresh)["kid"] == settings.jwt_key_id


def test_unknown_key_id_is_rejected() -> None:
    foreign = jwt.encode(
        _payload(),
        "foreign-secret-that-is-long-enough-123",
        algorithm=ALGORITHM,
        headers={"kid": "unknown"},
    )
    with pytest.raises(TokenError):
        decode_access_token(foreign)


def test_token_without_key_id_is_rejected() -> None:
    legacy = jwt.encode(_payload(), settings.secret_key, algorithm=ALGORITHM)
    with pytest.raises(TokenError):
        decode_access_token(legacy)
