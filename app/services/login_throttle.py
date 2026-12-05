"""Failed-login throttling shared by email and client IP."""

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.utils import utcnow
from app.models.login_attempt import LoginAttempt

_EMAIL_PREFIX = "email:"
_IP_PREFIX = "ip:"


def _keys(email: str, ip_address: str | None) -> list[str]:
    keys = [f"{_EMAIL_PREFIX}{email.lower()}"]
    if ip_address:
        keys.append(f"{_IP_PREFIX}{ip_address}")
    return keys


async def _get(db: AsyncSession, key: str) -> LoginAttempt | None:
    return (
        await db.execute(select(LoginAttempt).where(LoginAttempt.key == key))
    ).scalar_one_or_none()


async def seconds_until_unlocked(
    db: AsyncSession, email: str, ip_address: str | None
) -> int | None:
    """Return the remaining lock time in seconds, or ``None`` when allowed."""
    now = utcnow()
    longest: int | None = None
    for key in _keys(email, ip_address):
        attempt = await _get(db, key)
        if attempt is None or attempt.locked_until is None:
            continue
        remaining = int((attempt.locked_until - now).total_seconds())
        if remaining > 0:
            longest = max(longest or 0, remaining)
    return longest


def _should_lock(attempt: LoginAttempt, now) -> bool:
    window = timedelta(minutes=settings.login_window_minutes)
    return attempt.failed_count >= settings.login_max_attempts and (
        now - attempt.window_started_at <= window
    )


async def register_failure(
    db: AsyncSession, email: str, ip_address: str | None
) -> None:
    """Count a failed login and lock the key(s) once the threshold is crossed."""
    now = utcnow()
    window = timedelta(minutes=settings.login_window_minutes)

    for key in _keys(email, ip_address):
        attempt = await _get(db, key)
        if attempt is None:
            attempt = LoginAttempt(key=key, failed_count=0, window_started_at=now)
            db.add(attempt)

        if attempt.locked_until is not None and attempt.locked_until > now:
            continue

        if now - attempt.window_started_at > window:
            attempt.failed_count = 0
            attempt.window_started_at = now

        attempt.failed_count += 1
        attempt.locked_until = None

        if _should_lock(attempt, now):
            attempt.locked_until = now + timedelta(
                minutes=settings.login_lockout_minutes
            )

    await db.commit()


async def clear_failures(
    db: AsyncSession, email: str, ip_address: str | None
) -> None:
    """Forget failed attempts after a successful login."""
    await db.execute(
        delete(LoginAttempt).where(LoginAttempt.key.in_(_keys(email, ip_address)))
    )
    await db.commit()
