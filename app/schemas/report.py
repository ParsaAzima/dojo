"""Response models for the reporting endpoints."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.models.enums import PaymentMethod

GroupBy = Literal["day", "week", "month"]


class RevenueBucket(BaseModel):
    period: str
    count: int
    total: Decimal
    by_method: dict[PaymentMethod, Decimal]


class RevenueReport(BaseModel):
    date_from: date
    date_to: date
    group_by: GroupBy
    count: int
    total: Decimal
    by_method: dict[PaymentMethod, Decimal]
    buckets: list[RevenueBucket]


class AttendanceMemberRow(BaseModel):
    member_id: int
    member_name: str
    booked: int
    attended: int
    no_show: int
    attendance_rate: float


class AttendanceMemberReport(BaseModel):
    date_from: date
    date_to: date
    attended: int
    no_show: int
    rows: list[AttendanceMemberRow]


class AttendanceClassRow(BaseModel):
    session_id: int
    name: str
    starts_at: datetime
    trainer_id: int | None
    trainer_name: str | None
    capacity: int
    booked: int
    attended: int
    no_show: int
    fill_rate: float


class AttendanceClassReport(BaseModel):
    date_from: date
    date_to: date
    attended: int
    no_show: int
    rows: list[AttendanceClassRow]


class TrainerAttendanceRow(BaseModel):
    trainer_id: int | None
    trainer_name: str
    sessions: int
    attended: int
    no_show: int
    average_attendance: float


class TrainerAttendanceReport(BaseModel):
    date_from: date
    date_to: date
    attended: int
    no_show: int
    rows: list[TrainerAttendanceRow]


class ExpiringMembershipRow(BaseModel):
    membership_id: int
    member_id: int
    member_name: str
    plan_name: str
    end_date: date
    days_left: int


class ChurnedMemberRow(BaseModel):
    member_id: int
    member_name: str
    last_membership_id: int
    end_date: date
    days_since_expiry: int
    last_checkin_at: datetime | None


class MembershipReport(BaseModel):
    today: date
    expiring_days: int
    churn_days: int
    expiring: list[ExpiringMembershipRow]
    churned: list[ChurnedMemberRow]


class TrainerUtilisationRow(BaseModel):
    period: str
    trainer_id: int | None
    trainer_name: str
    sessions: int
    capacity: int
    booked: int
    attended: int
    utilisation: float


class TrainerUtilisationReport(BaseModel):
    date_from: date
    date_to: date
    group_by: GroupBy
    sessions: int
    capacity: int
    booked: int
    attended: int
    utilisation: float
    rows: list[TrainerUtilisationRow]
