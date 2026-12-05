from datetime import date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.core.security import TokenError
from app.models.checkin import CheckIn
from app.models.enums import MemberStatus, Role
from app.models.member import Member
from app.models.user import User
from app.schemas.checkin import CheckInCreate, CheckInRead, CheckInTokenRedeem
from app.schemas.common import Page
from app.services.branches import can_access_branch, scoped_branch_id
from app.services.checkin_tokens import decode_checkin_token
from app.services.checkins import close_checkin, create_checkin, get_open_checkin
from app.services.memberships import expire_stale_memberships, get_active_membership
from app.services.notifications import enqueue_welcome_after_first_checkin
from app.services.pagination import paginate

router = APIRouter(prefix="/checkins", tags=["checkins"])

FrontDesk = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


async def _get_checkin_or_404(db: AsyncSession, checkin_id: int) -> CheckIn:
    checkin = await db.get(CheckIn, checkin_id)
    if checkin is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Check-in not found"
        )
    return checkin


async def _perform_checkin(db: AsyncSession, member: Member, actor: User) -> CheckIn:
    """Apply the membership rules and record the visit."""
    if await get_open_checkin(db, member.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Member is already checked in",
        )

    membership = await get_active_membership(db, member.id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Member has no active membership",
        )

    if (
        membership.plan.sessions_limit is not None
        and membership.sessions_used >= membership.plan.sessions_limit
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Membership session limit has been reached",
        )

    checkin = await create_checkin(
        db, member=member, membership=membership, checked_in_by_id=actor.id
    )
    await enqueue_welcome_after_first_checkin(db, member)
    return checkin


@router.post("", response_model=CheckInRead, status_code=status.HTTP_201_CREATED)
async def check_in(payload: CheckInCreate, db: DbSession, current: FrontDesk) -> CheckIn:
    """Check a member in, validating their membership for today."""
    await expire_stale_memberships(db)

    member = await db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if member.status is not MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Member is inactive"
        )
    if not can_access_branch(current, member.branch_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Member belongs to another branch",
        )

    return await _perform_checkin(db, member, current)


@router.post(
    "/qr",
    response_model=CheckInRead,
    status_code=status.HTTP_201_CREATED,
    summary="Check a member in from a signed QR token",
)
async def qr_check_in(
    payload: CheckInTokenRedeem, db: DbSession, current: FrontDesk
) -> CheckIn:
    """Redeem a short-lived member token at the front desk."""
    try:
        member_id = decode_checkin_token(payload.token)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired check-in token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    await expire_stale_memberships(db)

    member = await db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if member.status is not MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Member is inactive"
        )
    if not can_access_branch(current, member.branch_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Member belongs to another branch",
        )

    return await _perform_checkin(db, member, current)


@router.get("", response_model=Page[CheckInRead])
async def list_checkins(
    db: DbSession,
    current: Staff,
    member_id: int | None = Query(default=None, gt=0),
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    open_only: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[CheckInRead]:
    query = select(CheckIn)
    count_query = select(func.count()).select_from(CheckIn)
    filters = []
    if member_id is not None:
        filters.append(CheckIn.member_id == member_id)
    if from_date is not None:
        filters.append(CheckIn.checked_in_at >= datetime.combine(from_date, time.min))
    if to_date is not None:
        filters.append(
            CheckIn.checked_in_at < datetime.combine(to_date + timedelta(days=1), time.min)
        )
    if open_only:
        filters.append(CheckIn.checked_out_at.is_(None))
    scoped = scoped_branch_id(current)
    if scoped is not None:
        filters.append(
            CheckIn.member_id.in_(select(Member.id).where(Member.branch_id == scoped))
        )
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db, query.order_by(CheckIn.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{checkin_id}", response_model=CheckInRead)
async def get_checkin(checkin_id: int, db: DbSession, _: Staff) -> CheckIn:
    return await _get_checkin_or_404(db, checkin_id)


@router.post("/{checkin_id}/checkout", response_model=CheckInRead)
async def check_out(checkin_id: int, db: DbSession, _: FrontDesk) -> CheckIn:
    checkin = await _get_checkin_or_404(db, checkin_id)
    if checkin.checked_out_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Member is already checked out"
        )
    return await close_checkin(db, checkin)
