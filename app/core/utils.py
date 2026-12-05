from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.config import settings


def utcnow() -> datetime:
    """Naive UTC timestamp.

    SQLite does not preserve timezone information, so the whole application
    stores and compares naive UTC datetimes to avoid aware/naive mismatches.
    """
    return datetime.now(UTC).replace(tzinfo=None)


def club_now() -> datetime:
    """Current time in the club's configured timezone (timezone-aware)."""
    return datetime.now(ZoneInfo(settings.club_timezone))


def club_today() -> date:
    """Today's calendar date at the club, not at UTC."""
    return club_now().date()


def days_from_now(days: int) -> datetime:
    return utcnow() + timedelta(days=days)
