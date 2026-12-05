from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.deps import DbSession, require_roles
from app.models.discount import DiscountCode
from app.models.enums import Role
from app.models.plan import Plan
from app.models.user import User
from app.schemas.common import Page
from app.schemas.discount import DiscountCodeCreate, DiscountCodeRead, DiscountCodeUpdate
from app.services.audit import record as audit_record
from app.services.discounts import get_discount_by_code
from app.services.pagination import paginate

router = APIRouter(prefix="/discounts", tags=["discounts"])

AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]


async def _get_discount_or_404(db: AsyncSession, discount_id: int) -> DiscountCode:
    discount = await db.get(DiscountCode, discount_id)
    if discount is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Discount code not found")
    return discount


@router.post("", response_model=DiscountCodeRead, status_code=status.HTTP_201_CREATED)
async def create_discount(
    payload: DiscountCodeCreate, request: Request, db: DbSession, current: AdminUser
) -> DiscountCode:
    """Create a percentage or fixed-amount promotional code."""
    if await get_discount_by_code(db, payload.code) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A discount code with this name already exists",
        )
    if payload.plan_id is not None and await db.get(Plan, payload.plan_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")

    discount = DiscountCode(**payload.model_dump())
    db.add(discount)
    await db.commit()
    await db.refresh(discount)
    await audit_record(
        db,
        actor_id=current.id,
        action="discount.created",
        entity_type="discount",
        entity_id=discount.id,
        detail=discount.code,
        request=request,
    )
    return discount


@router.get("", response_model=Page[DiscountCodeRead])
async def list_discounts(
    db: DbSession,
    _: Staff,
    search: str | None = Query(default=None, description="Match the code"),
    active_only: bool = Query(default=False),
    plan_id: int | None = Query(default=None, gt=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[DiscountCodeRead]:
    query = select(DiscountCode)
    count_query = select(func.count()).select_from(DiscountCode)
    filters: list[ColumnElement[bool]] = []
    if search:
        filters.append(DiscountCode.code.ilike(f"%{search.strip().upper()}%"))
    if active_only:
        filters.append(DiscountCode.is_active.is_(True))
    if plan_id is not None:
        filters.append(DiscountCode.plan_id == plan_id)
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db, query.order_by(DiscountCode.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{discount_id}", response_model=DiscountCodeRead)
async def get_discount(discount_id: int, db: DbSession, _: Staff) -> DiscountCode:
    return await _get_discount_or_404(db, discount_id)


@router.patch("/{discount_id}", response_model=DiscountCodeRead)
async def update_discount(
    discount_id: int,
    payload: DiscountCodeUpdate,
    request: Request,
    db: DbSession,
    current: AdminUser,
) -> DiscountCode:
    """Change validity, usage limits or switch a code on/off."""
    discount = await _get_discount_or_404(db, discount_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(discount, field, value)
    await db.commit()
    await db.refresh(discount)
    await audit_record(
        db,
        actor_id=current.id,
        action="discount.updated",
        entity_type="discount",
        entity_id=discount.id,
        detail=discount.code,
        request=request,
    )
    return discount
