import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings
from app.core.security import ALGORITHM, TokenError, decode_token

CHECKIN_TOKEN_TYPE = "checkin"


def create_checkin_token(
    member_id: int, ttl_seconds: int | None = None
) -> tuple[str, datetime]:
    """Return a short-lived signed token that identifies one member."""
    now = datetime.now(UTC)
    ttl = ttl_seconds if ttl_seconds is not None else settings.checkin_token_ttl_seconds
    expires_at = now + timedelta(seconds=ttl)
    payload = {
        "sub": str(member_id),
        "type": CHECKIN_TOKEN_TYPE,
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": expires_at,
    }
    token = jwt.encode(
        payload,
        settings.secret_key,
        algorithm=ALGORITHM,
        headers={"kid": settings.jwt_key_id},
    )
    return token, expires_at.replace(tzinfo=None)


def decode_checkin_token(token: str) -> int:
    """Return the member id encoded in a valid, unexpired check-in token."""
    payload = decode_token(token, expected_type=CHECKIN_TOKEN_TYPE)
    try:
        return int(payload["sub"])
    except (KeyError, ValueError, TypeError) as exc:
        raise TokenError("Invalid check-in token") from exc
