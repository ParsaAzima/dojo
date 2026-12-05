from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class DashboardRange(BaseModel):
    """Totals for one date window."""

    date_from: date
    date_to: date
    revenue: Decimal
    payments: int
    checkins: int
    new_members: int


class DashboardComparison(BaseModel):
    """A window compared with the equally long window before it."""

    current: DashboardRange
    previous: DashboardRange
    revenue_change_percent: float | None
    checkins_change_percent: float | None
    new_members_change_percent: float | None


class DashboardSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    club_name: str
    generated_at: datetime
    total_members: int
    active_members: int
    inactive_members: int
    new_members_this_month: int
    active_memberships: int
    expiring_in_7_days: int
    checkins_today: int
    open_checkins: int
    classes_today: int
    upcoming_classes: int
    revenue_today: Decimal
    revenue_this_month: Decimal
    today: date
    period: DashboardComparison
