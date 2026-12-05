"""Invitation and password-reset tokens.

Raw tokens are only ever returned to the caller once; the database keeps a
SHA-256 hash so a database leak does not expose usable links.
"""

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.core.utils import utcnow
from app.models.account_token import AccountToken
from app.models.enums import Role, TokenPurpose
from app.models.member import Member
from app.models.user import User
from app.services.users import get_user_by_email


class AccountError(Exception):
    """Raised when a member account cannot be created or reused."""


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def get_member_account(db: AsyncSession, member_id: int) -> User | None:
    return (
        await db.execute(select(User).where(User.member_id == member_id))
    ).scalar_one_or_none()


async def prepare_member_account(db: AsyncSession, member: Member) -> User:
    """Return the member's (inactive) account, creating it when missing."""
    user = await get_member_account(db, member.id)
    if user is not None:
        if user.is_active:
            raise AccountError("This member already has an active account")
        return user

    if not member.email:
        raise AccountError("The member needs an email address before inviting")

    if await get_user_by_email(db, member.email) is not None:
        raise AccountError("This email is already used by another account")

    user = User(
        email=member.email.lower(),
        full_name=f"{member.first_name} {member.last_name}".strip(),
        hashed_password=hash_password(secrets.token_urlsafe(32)),
        role=Role.MEMBER,
        member_id=member.id,
        is_active=False,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def issue_token(
    db: AsyncSession, user: User, purpose: TokenPurpose, expires_hours: int
) -> tuple[str, datetime]:
    # A new invite/reset link supersedes any previous unused one.
    await db.execute(
        update(AccountToken)
        .where(
            AccountToken.user_id == user.id,
            AccountToken.purpose == purpose,
            AccountToken.used_at.is_(None),
        )
        .values(used_at=utcnow())
    )

    token = secrets.token_urlsafe(32)
    expires_at = utcnow() + timedelta(hours=expires_hours)
    db.add(
        AccountToken(
            user_id=user.id,
            token_hash=_hash_token(token),
            purpose=purpose,
            expires_at=expires_at,
        )
    )
    await db.commit()
    return token, expires_at


async def consume_token(
    db: AsyncSession, token: str, purpose: TokenPurpose
) -> User | None:
    """Validate a token, mark it used and return its user."""
    if not token:
        return None

    record = (
        await db.execute(
            select(AccountToken).where(
                AccountToken.token_hash == _hash_token(token),
                AccountToken.purpose == purpose,
            )
        )
    ).scalar_one_or_none()

    if record is None or record.used_at is not None or record.expires_at <= utcnow():
        return None

    user = await db.get(User, record.user_id)
    if user is None:
        return None

    record.used_at = utcnow()
    await db.commit()
    return user
