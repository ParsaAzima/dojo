from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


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
