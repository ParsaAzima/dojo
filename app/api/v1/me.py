"""Self-service endpoints available to member accounts."""

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from app.core.deps import DbSession, MemberUser
from app.core.utils import utc_today
from app.models.checkin import CheckIn
from app.models.enums import MembershipStatus
from app.models.gym_class import Booking
from app.models.member import Member
from app.models.membership import Membership
from app.models.payment import Payment
from app.schemas.booking import BookingRead
from app.schemas.checkin import CheckInRead
from app.schemas.common import Page
from app.schemas.member import MemberRead
from app.schemas.membership import MembershipRead
from app.schemas.payment import PaymentRead
from app.services.memberships import expire_stale_memberships
from app.services.pagination import paginate

router = APIRouter(prefix="/me", tags=["me"])


@router.get("/profile", response_model=MemberRead, summary="My member profile")
async def my_profile(db: DbSession, user: MemberUser) -> Member:
    member = await db.get(Member, user.member_id)
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Member profile not found"
        )
    return member


@router.get("/membership", response_model=MembershipRead, summary="My current membership")
async def my_membership(db: DbSession, user: MemberUser) -> Membership:
    await expire_stale_memberships(db)
    membership = (
        await db.execute(
            select(Membership)
            .where(
                Membership.member_id == user.member_id,
                Membership.status == MembershipStatus.ACTIVE,
                Membership.end_date >= utc_today(),
            )
            .order_by(Membership.end_date.desc(), Membership.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No active membership"
        )
    return membership


@router.get("/checkins", response_model=Page[CheckInRead], summary="My visit history")
async def my_checkins(
    db: DbSession,
    user: MemberUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[CheckInRead]:
    query = select(CheckIn).where(CheckIn.member_id == user.member_id)
    count_query = (
        select(func.count())
        .select_from(CheckIn)
        .where(CheckIn.member_id == user.member_id)
    )
    total, items = await paginate(
        db,
        query.order_by(CheckIn.checked_in_at.desc(), CheckIn.id.desc()),
        count_query,
        skip=skip,
        limit=limit,
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/payments", response_model=Page[PaymentRead], summary="My payments")
async def my_payments(
    db: DbSession,
    user: MemberUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[PaymentRead]:
    query = select(Payment).where(Payment.member_id == user.member_id)
    count_query = (
        select(func.count())
        .select_from(Payment)
        .where(Payment.member_id == user.member_id)
    )
    total, items = await paginate(
        db, query.order_by(Payment.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/bookings", response_model=Page[BookingRead], summary="My class bookings")
async def my_bookings(
    db: DbSession,
    user: MemberUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[BookingRead]:
    query = select(Booking).where(Booking.member_id == user.member_id)
    count_query = (
        select(func.count())
        .select_from(Booking)
        .where(Booking.member_id == user.member_id)
    )
    total, items = await paginate(
        db, query.order_by(Booking.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)
