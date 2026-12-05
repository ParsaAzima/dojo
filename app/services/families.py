from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import MembershipStatus, MemberStatus, PaymentStatus
from app.models.family import Family
from app.models.member import Member
from app.models.membership import Membership
from app.models.payment import Payment
from app.schemas.family import FamilySummary


async def family_member_ids(db: AsyncSession, family_id: int) -> list[int]:
    result = await db.execute(select(Member.id).where(Member.family_id == family_id))
    return list(result.scalars().all())


async def build_family_summary(db: AsyncSession, family: Family) -> FamilySummary:
    member_ids = await family_member_ids(db, family.id)

    active_members = 0
    active_memberships = 0
    total_paid = Decimal("0.00")
    if member_ids:
        active_members = (
            await db.execute(
                select(func.count())
                .select_from(Member)
                .where(
                    Member.id.in_(member_ids),
                    Member.status == MemberStatus.ACTIVE,
                )
            )
        ).scalar_one()
        active_memberships = (
            await db.execute(
                select(func.count())
                .select_from(Membership)
                .where(
                    Membership.member_id.in_(member_ids),
                    Membership.status.in_(
                        (MembershipStatus.ACTIVE, MembershipStatus.FROZEN)
                    ),
                )
            )
        ).scalar_one()
        total_paid = (
            await db.execute(
                select(func.coalesce(func.sum(Payment.amount), 0)).where(
                    Payment.member_id.in_(member_ids),
                    Payment.status == PaymentStatus.PAID,
                )
            )
        ).scalar_one()

    return FamilySummary(
        id=family.id,
        name=family.name,
        member_count=len(member_ids),
        active_member_count=active_members,
        active_membership_count=active_memberships,
        total_paid=Decimal(total_paid),
    )
