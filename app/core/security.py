"""Password hashing and JWT helpers."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from app.core.config import settings

ALGORITHM = "HS256"
# bcrypt only considers the first 72 bytes of a password.
_BCRYPT_MAX_BYTES = 72


class TokenError(Exception):
    """Raised when a JWT is missing, malformed, expired or of the wrong type."""


def _password_bytes(password: str) -> bytes:
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(_password_bytes(plain_password), hashed_password.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def _signing_keys() -> dict[str, str]:
    keys = {settings.jwt_key_id: settings.secret_key}
    # Keys kept only for verification while old tokens age out.
    keys.update(settings.jwt_previous_keys)
    return keys


def _encode(payload: dict[str, Any]) -> str:
    return jwt.encode(
        payload,
        settings.secret_key,
        algorithm=ALGORITHM,
        headers={"kid": settings.jwt_key_id},
    )


def create_access_token(
    subject: str, token_version: int = 0, expires_minutes: int | None = None
) -> str:
    now = datetime.now(UTC)
    expire_minutes = expires_minutes or settings.access_token_expire_minutes
    payload: dict[str, Any] = {
        "sub": subject,
        "type": "access",
        "ver": token_version,
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": now + timedelta(minutes=expire_minutes),
    }
    return _encode(payload)


def create_refresh_token(subject: str, jti: str) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": "refresh",
        "jti": jti,
        "iat": now,
        "exp": now + timedelta(days=settings.refresh_token_expire_days),
    }
    return _encode(payload)


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    try:
        header = jwt.get_unverified_header(token)
        key = _signing_keys().get(header.get("kid", ""))
        if key is None:
            raise TokenError("Unknown token signing key")
        payload = jwt.decode(token, key, algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:  # covers expired, invalid signature, malformed
        raise TokenError("Invalid or expired token") from exc

    if payload.get("type") != expected_type or not payload.get("sub"):
        raise TokenError("Invalid token payload")
    return payload


def decode_access_token(token: str) -> dict[str, Any]:
    return decode_token(token, expected_type="access")
