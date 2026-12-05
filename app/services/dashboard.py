from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.utils import utc_today, utcnow
from app.models.checkin import CheckIn
from app.models.enums import (
    MembershipStatus,
    MemberStatus,
    PaymentStatus,
)
from app.models.gym_class import ClassSession
from app.models.member import Member
from app.models.membership import Membership
from app.models.payment import Payment
from app.schemas.dashboard import (
    DashboardComparison,
    DashboardRange,
    DashboardSummary,
)
from app.services.memberships import expire_stale_memberships


async def _count(db: AsyncSession, query) -> int:
    return (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()


async def _sum_payments(db: AsyncSession, start: datetime, end: datetime) -> Decimal:
    result = await db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.status == PaymentStatus.PAID,
            Payment.paid_at >= start,
            Payment.paid_at < end,
        )
    )
    return Decimal(str(result.scalar_one()))


def _percent_change(current: Decimal | int, previous: Decimal | int) -> float | None:
    """Growth relative to the previous window; ``None`` when it was empty."""
    if previous == 0:
        return None
    return round(float((Decimal(current) - Decimal(previous)) / Decimal(previous) * 100), 2)


async def _range_stats(
    db: AsyncSession, date_from: date, date_to: date
) -> DashboardRange:
    start = datetime.combine(date_from, time.min)
    end = datetime.combine(date_to + timedelta(days=1), time.min)
    return DashboardRange(
        date_from=date_from,
        date_to=date_to,
        revenue=await _sum_payments(db, start, end),
        payments=await _count(
            db,
            select(Payment.id).where(
                Payment.status == PaymentStatus.PAID,
                Payment.paid_at >= start,
                Payment.paid_at < end,
            ),
        ),
        checkins=await _count(
            db,
            select(CheckIn.id).where(
                CheckIn.checked_in_at >= start, CheckIn.checked_in_at < end
            ),
        ),
        new_members=await _count(
            db,
            select(Member.id).where(
                Member.joined_at >= date_from, Member.joined_at <= date_to
            ),
        ),
    )


async def build_summary(
    db: AsyncSession,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> DashboardSummary:
    await expire_stale_memberships(db)

    now = utcnow()
    today = utc_today()
    today_start = datetime.combine(today, time.min)
    tomorrow_start = today_start + timedelta(days=1)
    month_start = datetime.combine(today.replace(day=1), time.min)
    expiring_until = today_start + timedelta(days=8)  # today + 7 days, inclusive
    week_ahead = now + timedelta(days=7)

    total_members = await _count(db, select(Member.id))
    active_members = await _count(db, select(Member.id).where(Member.status == MemberStatus.ACTIVE))
    inactive_members = total_members - active_members
    new_members = await _count(
        db, select(Member.id).where(Member.joined_at >= today.replace(day=1))
    )

    active_memberships = await _count(
        db, select(Membership.id).where(Membership.status == MembershipStatus.ACTIVE)
    )
    expiring = await _count(
        db,
        select(Membership.id).where(
            Membership.status == MembershipStatus.ACTIVE,
            Membership.end_date >= today,
            Membership.end_date < expiring_until,
        ),
    )

    checkins_today = await _count(
        db,
        select(CheckIn.id).where(
            CheckIn.checked_in_at >= today_start, CheckIn.checked_in_at < tomorrow_start
        ),
    )
    open_checkins = await _count(
        db, select(CheckIn.id).where(CheckIn.checked_out_at.is_(None))
    )

    classes_today = await _count(
        db,
        select(ClassSession.id).where(
            ClassSession.is_cancelled.is_(False),
            ClassSession.starts_at >= today_start,
            ClassSession.starts_at < tomorrow_start,
        ),
    )
    upcoming_classes = await _count(
        db,
        select(ClassSession.id).where(
            ClassSession.is_cancelled.is_(False),
            ClassSession.starts_at >= now,
            ClassSession.starts_at <= week_ahead,
        ),
    )

    range_to = date_to or today
    range_from = date_from or (range_to - timedelta(days=29))
    span = (range_to - range_from).days + 1
    previous_to = range_from - timedelta(days=1)
    previous_from = previous_to - timedelta(days=span - 1)

    current_range = await _range_stats(db, range_from, range_to)
    previous_range = await _range_stats(db, previous_from, previous_to)

    return DashboardSummary(
        club_name=settings.club_name,
        generated_at=now,
        total_members=total_members,
        active_members=active_members,
        inactive_members=inactive_members,
        new_members_this_month=new_members,
        active_memberships=active_memberships,
        expiring_in_7_days=expiring,
        checkins_today=checkins_today,
        open_checkins=open_checkins,
        classes_today=classes_today,
        upcoming_classes=upcoming_classes,
        revenue_today=await _sum_payments(db, today_start, tomorrow_start),
        revenue_this_month=await _sum_payments(db, month_start, tomorrow_start),
        today=today,
        period=DashboardComparison(
            current=current_range,
            previous=previous_range,
            revenue_change_percent=_percent_change(
                current_range.revenue, previous_range.revenue
            ),
            checkins_change_percent=_percent_change(
                current_range.checkins, previous_range.checkins
            ),
            new_members_change_percent=_percent_change(
                current_range.new_members, previous_range.new_members
            ),
        ),
    )
