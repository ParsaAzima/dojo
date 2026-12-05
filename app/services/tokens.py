import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.core.utils import utcnow
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import Token


class TokenPairError(Exception):
    """Raised when a refresh token is invalid, expired, revoked or reused."""


def _build_token(user: User, jti: str) -> Token:
    return Token(
        access_token=create_access_token(str(user.id), user.token_version),
        refresh_token=create_refresh_token(str(user.id), jti),
        expires_in=settings.access_token_expire_minutes * 60,
        refresh_expires_in=settings.refresh_token_expire_days * 24 * 60 * 60,
    )


async def issue_token_pair(
    db: AsyncSession,
    user: User,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
    commit: bool = True,
) -> tuple[Token, str]:
    """Create an access/refresh pair and persist the refresh token state."""
    jti = uuid.uuid4().hex
    db.add(
        RefreshToken(
            user_id=user.id,
            jti=jti,
            expires_at=utcnow() + timedelta(days=settings.refresh_token_expire_days),
            user_agent=(user_agent or "")[:255] or None,
            ip_address=ip_address,
        )
    )
    if commit:
        await db.commit()
    return _build_token(user, jti), jti


async def revoke_all_refresh_tokens(db: AsyncSession, user_id: int, *, commit: bool = True) -> int:
    result = await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    if commit:
        await db.commit()
    return getattr(result, "rowcount", 0) or 0


async def logout_user(db: AsyncSession, user: User) -> None:
    """Invalidate every access token (via token version) and refresh token."""
    user.token_version += 1
    await revoke_all_refresh_tokens(db, user.id, commit=False)
    await db.commit()


async def rotate_refresh_token(
    db: AsyncSession,
    refresh_token: str,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> Token:
    """Exchange a refresh token for a new pair, rotating (and revoking) the old one."""
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
        jti = payload.get("jti")
        user_id = int(payload["sub"])
    except (TokenError, KeyError, ValueError, TypeError):
        raise TokenPairError("Invalid or expired refresh token") from None

    if not jti:
        raise TokenPairError("Invalid or expired refresh token")

    record = (
        await db.execute(select(RefreshToken).where(RefreshToken.jti == jti))
    ).scalar_one_or_none()
    if record is None or record.user_id != user_id:
        raise TokenPairError("Invalid or expired refresh token")

    if record.revoked_at is not None:
        # Reuse of a rotated token is a strong signal of theft: kill the family.
        await revoke_all_refresh_tokens(db, record.user_id)
        raise TokenPairError("Refresh token has already been used")

    if record.expires_at <= utcnow():
        raise TokenPairError("Invalid or expired refresh token")

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise TokenPairError("Account is not available")

    new_token, new_jti = await issue_token_pair(
        db,
        user,
        user_agent=user_agent,
        ip_address=ip_address,
        commit=False,
    )
    record.revoked_at = utcnow()
    record.replaced_by_jti = new_jti
    await db.commit()
    return new_token
