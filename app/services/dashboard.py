from datetime import datetime, time, timedelta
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
from app.schemas.dashboard import DashboardSummary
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


async def build_summary(db: AsyncSession) -> DashboardSummary:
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
    )
