from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.models.enums import MemberStatus, Role
from app.models.family import Family
from app.models.member import Member
from app.models.membership import Membership
from app.models.payment import Payment
from app.models.user import User
from app.schemas.common import Page
from app.schemas.family import (
    FamilyCreate,
    FamilyMemberChange,
    FamilyRead,
    FamilySummary,
    FamilyUpdate,
)
from app.schemas.membership import MembershipRead
from app.schemas.payment import PaymentRead
from app.services.audit import record as audit_record
from app.services.families import build_family_summary, family_member_ids
from app.services.pagination import paginate

router = APIRouter(prefix="/families", tags=["families"])

FrontDesk = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


async def _get_family_or_404(db: AsyncSession, family_id: int) -> Family:
    family = await db.get(Family, family_id)
    if family is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Family not found"
        )
    return family


async def _reload(db: AsyncSession, family_id: int) -> Family:
    result = await db.execute(
        select(Family)
        .where(Family.id == family_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


@router.post("", response_model=FamilyRead, status_code=status.HTTP_201_CREATED)
async def create_family(
    payload: FamilyCreate, request: Request, db: DbSession, current: FrontDesk
) -> Family:
    """Open a billing account that several members can share."""
    family = Family(**payload.model_dump())
    db.add(family)
    await db.commit()
    family = await _reload(db, family.id)
    await audit_record(
        db,
        actor_id=current.id,
        action="family.created",
        entity_type="family",
        entity_id=family.id,
        detail=family.name,
        request=request,
    )
    return family


@router.get("", response_model=Page[FamilyRead])
async def list_families(
    db: DbSession,
    _: Staff,
    search: str | None = Query(default=None, description="Name, email or phone"),
    active_only: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[FamilyRead]:
    query = select(Family)
    count_query = select(func.count()).select_from(Family)
    filters = []
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Family.name.ilike(pattern),
                Family.billing_email.ilike(pattern),
                Family.billing_phone.ilike(pattern),
            )
        )
    if active_only:
        filters.append(Family.is_active.is_(True))
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db, query.order_by(Family.name, Family.id), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{family_id}", response_model=FamilyRead)
async def get_family(family_id: int, db: DbSession, _: Staff) -> Family:
    return await _get_family_or_404(db, family_id)


@router.patch("/{family_id}", response_model=FamilyRead)
async def update_family(
    family_id: int, payload: FamilyUpdate, db: DbSession, _: FrontDesk
) -> Family:
    family = await _get_family_or_404(db, family_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(family, field, value)
    await db.commit()
    return await _reload(db, family.id)


@router.post("/{family_id}/members", response_model=FamilyRead)
async def attach_member(
    family_id: int, payload: FamilyMemberChange, db: DbSession, _: FrontDesk
) -> Family:
    """Add an active member to the family billing account."""
    family = await _get_family_or_404(db, family_id)
    if not family.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Family is inactive"
        )
    member = await db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Member not found"
        )
    if member.status is not MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive members cannot join a family",
        )
    if member.family_id is not None:
        if member.family_id == family.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Member already belongs to this family",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Member already belongs to another family",
        )

    member.family_id = family.id
    await db.commit()
    return await _reload(db, family.id)


@router.delete("/{family_id}/members/{member_id}", response_model=FamilyRead)
async def detach_member(
    family_id: int, member_id: int, db: DbSession, _: FrontDesk
) -> Family:
    family = await _get_family_or_404(db, family_id)
    member = await db.get(Member, member_id)
    if member is None or member.family_id != family.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member does not belong to this family",
        )
    member.family_id = None
    await db.commit()
    return await _reload(db, family.id)


@router.get("/{family_id}/summary", response_model=FamilySummary)
async def family_summary(family_id: int, db: DbSession, _: Staff) -> FamilySummary:
    family = await _get_family_or_404(db, family_id)
    return await build_family_summary(db, family)


@router.get("/{family_id}/payments", response_model=Page[PaymentRead])
async def family_payments(
    family_id: int,
    db: DbSession,
    _: Staff,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[PaymentRead]:
    """All payments made by members of the family."""
    await _get_family_or_404(db, family_id)
    member_ids = await family_member_ids(db, family_id)
    query = select(Payment).where(Payment.member_id.in_(member_ids))
    count_query = (
        select(func.count()).select_from(Payment).where(Payment.member_id.in_(member_ids))
    )
    total, items = await paginate(
        db, query.order_by(Payment.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{family_id}/memberships", response_model=list[MembershipRead])
async def family_memberships(
    family_id: int, db: DbSession, _: Staff
) -> list[Membership]:
    """Membership history for every member of the family."""
    await _get_family_or_404(db, family_id)
    member_ids = await family_member_ids(db, family_id)
    result = await db.execute(
        select(Membership)
        .where(Membership.member_id.in_(member_ids))
        .order_by(Membership.end_date.desc(), Membership.id.desc())
    )
    return list(result.scalars().all())
