from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import utc_today
from app.models.enums import MembershipStatus
from app.models.member import Member
from app.models.membership import Membership
from app.models.plan import Plan


async def expire_stale_memberships(db: AsyncSession) -> int:
    """Mark active memberships past their end date as expired."""
    result = await db.execute(
        update(Membership)
        .where(
            Membership.status == MembershipStatus.ACTIVE,
            Membership.end_date < utc_today(),
        )
        .values(status=MembershipStatus.EXPIRED)
    )
    if result.rowcount:
        await db.commit()
    return result.rowcount or 0


async def find_overlapping_membership(
    db: AsyncSession, member_id: int, start_date: date, end_date: date
) -> Membership | None:
    result = await db.execute(
        select(Membership)
        .where(
            Membership.member_id == member_id,
            Membership.status == MembershipStatus.ACTIVE,
            Membership.start_date <= end_date,
            Membership.end_date >= start_date,
        )
        .limit(1)
    )
    return result.scalar_one_or_none()


async def get_active_membership(
    db: AsyncSession, member_id: int, on_date: date | None = None
) -> Membership | None:
    target = on_date or utc_today()
    result = await db.execute(
        select(Membership)
        .where(
            Membership.member_id == member_id,
            Membership.status == MembershipStatus.ACTIVE,
            Membership.start_date <= target,
            Membership.end_date >= target,
        )
        .order_by(Membership.end_date.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def _reload(db: AsyncSession, membership_id: int) -> Membership:
    result = await db.execute(
        select(Membership)
        .where(Membership.id == membership_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def create_membership(
    db: AsyncSession,
    *,
    member: Member,
    plan: Plan,
    start_date: date,
    price_paid: Decimal | None = None,
    notes: str | None = None,
) -> Membership:
    membership = Membership(
        member_id=member.id,
        plan_id=plan.id,
        start_date=start_date,
        end_date=start_date + timedelta(days=plan.duration_days),
        price_paid=price_paid if price_paid is not None else plan.price,
        notes=notes,
    )
    db.add(membership)
    await db.commit()
    return await _reload(db, membership.id)


async def cancel_membership(db: AsyncSession, membership: Membership) -> Membership:
    membership.status = MembershipStatus.CANCELLED
    await db.commit()
    return await _reload(db, membership.id)
