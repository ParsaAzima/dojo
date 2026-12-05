from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import utcnow
from app.models.checkin import CheckIn
from app.models.member import Member
from app.models.membership import Membership


async def get_open_checkin(db: AsyncSession, member_id: int) -> CheckIn | None:
    result = await db.execute(
        select(CheckIn)
        .where(CheckIn.member_id == member_id, CheckIn.checked_out_at.is_(None))
        .order_by(CheckIn.id.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def reload_checkin(db: AsyncSession, checkin_id: int) -> CheckIn:
    result = await db.execute(
        select(CheckIn)
        .where(CheckIn.id == checkin_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def create_checkin(
    db: AsyncSession,
    *,
    member: Member,
    membership: Membership,
    checked_in_by_id: int | None,
) -> CheckIn:
    checkin = CheckIn(
        member_id=member.id,
        membership_id=membership.id,
        checked_in_by_id=checked_in_by_id,
    )
    if membership.plan.sessions_limit is not None:
        membership.sessions_used += 1
    db.add(checkin)
    await db.commit()
    return await reload_checkin(db, checkin.id)


async def close_checkin(db: AsyncSession, checkin: CheckIn) -> CheckIn:
    checkin.checked_out_at = utcnow()
    await db.commit()
    return await reload_checkin(db, checkin.id)
