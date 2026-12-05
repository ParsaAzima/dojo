from datetime import UTC, datetime, timedelta


def utcnow() -> datetime:
    """Naive UTC timestamp.

    SQLite does not preserve timezone information, so the whole application
    stores and compares naive UTC datetimes to avoid aware/naive mismatches.
    """
    return datetime.now(UTC).replace(tzinfo=None)


def utc_today():
    return utcnow().date()


def days_from_now(days: int) -> datetime:
    return utcnow() + timedelta(days=days)
