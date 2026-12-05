"""Message bodies for the built-in notification templates.

Keeping the copy in one module makes it easy to localise later without touching
the scheduling logic.
"""

from datetime import date
from decimal import Decimal


def membership_expiry(
    club_name: str, member_name: str, days_left: int, end_date: date
) -> str:
    return (
        f"Hi {member_name}, your {club_name} membership ends in "
        f"{days_left} day(s) on {end_date.isoformat()}. "
        "Renew at the front desk to keep training with us."
    )


def membership_expiry_subject(club_name: str, days_left: int) -> str:
    return f"Your {club_name} membership ends in {days_left} day(s)"


def payment_pending(
    club_name: str, member_name: str, payment_id: int, amount: Decimal
) -> str:
    return (
        f"Hi {member_name}, payment #{payment_id} of {amount} is still pending "
        f"at {club_name}. Please settle it at the front desk."
    )


def payment_pending_subject(club_name: str) -> str:
    return f"Pending payment at {club_name}"


def welcome(club_name: str, member_name: str) -> str:
    return (
        f"Welcome to {club_name}, {member_name}! "
        "Your first check-in is recorded. See you on the mat."
    )


def welcome_subject(club_name: str) -> str:
    return f"Welcome to {club_name}"
