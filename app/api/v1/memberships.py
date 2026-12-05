from datetime import timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.core.utils import utc_today
from app.models.enums import MembershipStatus, MemberStatus, Role
from app.models.member import Member
from app.models.membership import Membership, MembershipFreeze
from app.models.plan import Plan
from app.models.user import User
from app.schemas.common import Page
from app.schemas.membership import (
    MembershipCreate,
    MembershipFreezeCreate,
    MembershipFreezeRead,
    MembershipRead,
)
from app.services.audit import record as audit_record
from app.services.discounts import (
    DiscountError,
    price_with_discount,
    validate_discount,
)
from app.services.memberships import (
    MembershipStateError,
    cancel_membership,
    create_membership,
    expire_stale_memberships,
    find_overlapping_membership,
    freeze_membership,
    unfreeze_membership,
)
from app.services.pagination import paginate

router = APIRouter(prefix="/memberships", tags=["memberships"])

FrontDesk = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


async def _get_membership_or_404(db: AsyncSession, membership_id: int) -> Membership:
    membership = await db.get(Membership, membership_id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found"
        )
    return membership


@router.post("", response_model=MembershipRead, status_code=status.HTTP_201_CREATED)
async def subscribe_member(payload: MembershipCreate, db: DbSession, _: FrontDesk) -> Membership:
    """Sell a plan to a member and open a new subscription."""
    await expire_stale_memberships(db)

    member = await db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if member.status is not MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot sell a membership to an inactive member",
        )

    plan = await db.get(Plan, payload.plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")
    if not plan.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Plan is no longer available"
        )

    start_date = payload.start_date or utc_today()
    end_date = start_date + timedelta(days=plan.duration_days)
    overlapping = await find_overlapping_membership(db, member.id, start_date, end_date)
    if overlapping is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Member already has an active membership overlapping this period "
                f"(membership #{overlapping.id} ends {overlapping.end_date.isoformat()})"
            ),
        )

    discount = None
    discount_amount = Decimal("0.00")
    price_paid = payload.price_paid
    if payload.discount_code:
        if price_paid is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Use either price_paid or a discount code, not both",
            )
        try:
            discount = await validate_discount(
                db, payload.discount_code, plan_id=plan.id, on_date=start_date
            )
        except DiscountError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        price_paid, discount_amount = price_with_discount(discount, plan.price)

    return await create_membership(
        db,
        member=member,
        plan=plan,
        start_date=start_date,
        price_paid=price_paid,
        discount=discount,
        discount_amount=discount_amount,
        notes=payload.notes,
    )


@router.get("", response_model=Page[MembershipRead])
async def list_memberships(
    db: DbSession,
    _: Staff,
    member_id: int | None = Query(default=None, gt=0),
    membership_status: Annotated[MembershipStatus | None, Query(alias="status")] = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[MembershipRead]:
    await expire_stale_memberships(db)

    query = select(Membership)
    count_query = select(func.count()).select_from(Membership)
    filters = []
    if member_id is not None:
        filters.append(Membership.member_id == member_id)
    if membership_status is not None:
        filters.append(Membership.status == membership_status)
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db,
        query.order_by(Membership.id.desc()),
        count_query,
        skip=skip,
        limit=limit,
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{membership_id}", response_model=MembershipRead)
async def get_membership(membership_id: int, db: DbSession, _: Staff) -> Membership:
    return await _get_membership_or_404(db, membership_id)


@router.post("/{membership_id}/cancel", response_model=MembershipRead)
async def cancel(
    membership_id: int, request: Request, db: DbSession, current: FrontDesk
) -> Membership:
    membership = await _get_membership_or_404(db, membership_id)
    if membership.status is not MembershipStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only active memberships can be cancelled (current: {membership.status})",
        )
    cancelled = await cancel_membership(db, membership)
    await audit_record(
        db,
        actor_id=current.id,
        action="membership.cancel",
        entity_type="membership",
        entity_id=cancelled.id,
        request=request,
    )
    return cancelled


@router.get("/{membership_id}/freezes", response_model=list[MembershipFreezeRead])
async def list_freezes(
    membership_id: int, db: DbSession, _: Staff
) -> list[MembershipFreeze]:
    membership = await _get_membership_or_404(db, membership_id)
    return list(membership.freezes)


@router.post(
    "/{membership_id}/freeze",
    response_model=MembershipFreezeRead,
    status_code=status.HTTP_201_CREATED,
)
async def freeze(
    membership_id: int,
    payload: MembershipFreezeCreate,
    request: Request,
    db: DbSession,
    current: FrontDesk,
) -> MembershipFreeze:
    """Pause a membership and extend its end date by the frozen days."""
    membership = await _get_membership_or_404(db, membership_id)
    try:
        freeze = await freeze_membership(
            db,
            membership,
            days=payload.days,
            reason=payload.reason,
            start_date=payload.start_date,
        )
    except MembershipStateError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    await audit_record(
        db,
        actor_id=current.id,
        action="membership.freeze",
        entity_type="membership",
        entity_id=membership.id,
        request=request,
    )
    return freeze


@router.post("/{membership_id}/unfreeze", response_model=MembershipRead)
async def unfreeze(
    membership_id: int, request: Request, db: DbSession, current: FrontDesk
) -> Membership:
    """Resume a frozen membership and shorten the paused period if unused."""
    membership = await _get_membership_or_404(db, membership_id)
    try:
        resumed = await unfreeze_membership(db, membership)
    except MembershipStateError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    await audit_record(
        db,
        actor_id=current.id,
        action="membership.unfreeze",
        entity_type="membership",
        entity_id=resumed.id,
        request=request,
    )
    return resumed
