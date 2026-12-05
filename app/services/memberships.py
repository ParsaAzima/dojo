from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import club_today
from app.models.discount import DiscountCode
from app.models.enums import MembershipStatus
from app.models.member import Member
from app.models.membership import Membership, MembershipFreeze
from app.models.plan import Plan


class MembershipStateError(Exception):
    """The membership cannot perform the requested transition (HTTP 400)."""


ACTIVE_LIKE = (MembershipStatus.ACTIVE, MembershipStatus.FROZEN)


async def expire_stale_memberships(db: AsyncSession) -> int:
    """Mark memberships past their end date as expired."""
    result = await db.execute(
        update(Membership)
        .where(
            Membership.status.in_(ACTIVE_LIKE),
            Membership.end_date < club_today(),
        )
        .values(status=MembershipStatus.EXPIRED)
    )
    updated = getattr(result, "rowcount", 0) or 0
    if updated:
        await db.commit()
    return updated


async def find_overlapping_membership(
    db: AsyncSession, member_id: int, start_date: date, end_date: date
) -> Membership | None:
    result = await db.execute(
        select(Membership)
        .where(
            Membership.member_id == member_id,
            Membership.status.in_(ACTIVE_LIKE),
            Membership.start_date <= end_date,
            Membership.end_date >= start_date,
        )
        .limit(1)
    )
    return result.scalar_one_or_none()


async def get_active_membership(
    db: AsyncSession, member_id: int, on_date: date | None = None
) -> Membership | None:
    target = on_date or club_today()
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


async def get_current_membership(db: AsyncSession, member_id: int) -> Membership | None:
    """The membership to show a member: active first, otherwise a frozen one."""
    active = await get_active_membership(db, member_id)
    if active is not None:
        return active
    result = await db.execute(
        select(Membership)
        .where(
            Membership.member_id == member_id,
            Membership.status == MembershipStatus.FROZEN,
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
    discount: DiscountCode | None = None,
    discount_amount: Decimal = Decimal("0.00"),
    notes: str | None = None,
) -> Membership:
    membership = Membership(
        member_id=member.id,
        plan_id=plan.id,
        start_date=start_date,
        end_date=start_date + timedelta(days=plan.duration_days),
        price_paid=price_paid if price_paid is not None else plan.price,
        discount_code_id=discount.id if discount is not None else None,
        discount_amount=discount_amount,
        notes=notes,
    )
    if discount is not None:
        discount.times_used += 1
    db.add(membership)
    await db.commit()
    return await _reload(db, membership.id)


async def cancel_membership(db: AsyncSession, membership: Membership) -> Membership:
    membership.status = MembershipStatus.CANCELLED
    await db.commit()
    return await _reload(db, membership.id)


async def freeze_membership(
    db: AsyncSession,
    membership: Membership,
    *,
    days: int,
    reason: str | None = None,
    start_date: date | None = None,
) -> MembershipFreeze:
    """Pause an active membership and push its end date out by ``days``."""
    if membership.status is not MembershipStatus.ACTIVE:
        raise MembershipStateError(
            f"Only active memberships can be frozen (current: {membership.status})"
        )

    start = start_date or club_today()
    if start < club_today():
        raise MembershipStateError("A freeze cannot start in the past")
    end = start + timedelta(days=days - 1)
    if end > membership.end_date:
        raise MembershipStateError(
            f"The freeze would end after the membership (ends {membership.end_date.isoformat()})"
        )

    freeze = MembershipFreeze(
        membership_id=membership.id,
        start_date=start,
        end_date=end,
        days=days,
        reason=reason,
    )
    membership.status = MembershipStatus.FROZEN
    membership.end_date = membership.end_date + timedelta(days=days)
    db.add(freeze)
    await db.commit()

    result = await db.execute(
        select(MembershipFreeze)
        .where(MembershipFreeze.id == freeze.id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def unfreeze_membership(
    db: AsyncSession, membership: Membership, on_date: date | None = None
) -> Membership:
    """Resume a frozen membership and restore the unused part of the pause."""
    if membership.status is not MembershipStatus.FROZEN:
        raise MembershipStateError(
            f"Only frozen memberships can be resumed (current: {membership.status})"
        )

    result = await db.execute(
        select(MembershipFreeze)
        .where(
            MembershipFreeze.membership_id == membership.id,
            MembershipFreeze.cancelled_on.is_(None),
        )
        .order_by(MembershipFreeze.id.desc())
        .limit(1)
    )
    freeze = result.scalars().first()
    if freeze is None:
        # Nothing to unwind; just put the membership back in service.
        membership.status = MembershipStatus.ACTIVE
        await db.commit()
        return await _reload(db, membership.id)

    today = on_date or club_today()
    used = min(freeze.days, max((today - freeze.start_date).days + 1, 1))
    remaining = freeze.days - used

    freeze.cancelled_on = today
    freeze.end_date = freeze.start_date + timedelta(days=used - 1)
    membership.end_date = membership.end_date - timedelta(days=remaining)
    membership.status = MembershipStatus.ACTIVE
    await db.commit()
    return await _reload(db, membership.id)
