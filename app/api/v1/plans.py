from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.models.enums import Role
from app.models.plan import Plan
from app.models.user import User
from app.schemas.common import Page
from app.schemas.plan import PlanCreate, PlanRead, PlanUpdate
from app.services.audit import record as audit_record
from app.services.pagination import paginate

router = APIRouter(prefix="/plans", tags=["plans"])

AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


async def _get_plan_or_404(db: AsyncSession, plan_id: int) -> Plan:
    plan = await db.get(Plan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")
    return plan


async def _ensure_name_available(db: AsyncSession, name: str, *, exclude_id: int | None = None):
    query = select(Plan.id).where(Plan.name == name)
    if exclude_id is not None:
        query = query.where(Plan.id != exclude_id)
    if (await db.execute(query)).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A plan with this name already exists",
        )


@router.post("", response_model=PlanRead, status_code=status.HTTP_201_CREATED)
async def create_plan(payload: PlanCreate, db: DbSession, _: AdminUser) -> Plan:
    await _ensure_name_available(db, payload.name.strip())
    plan = Plan(**payload.model_dump())
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return plan


@router.get("", response_model=Page[PlanRead])
async def list_plans(
    db: DbSession,
    _: Staff,
    active_only: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[PlanRead]:
    query = select(Plan)
    count_query = select(func.count()).select_from(Plan)
    if active_only:
        query = query.where(Plan.is_active.is_(True))
        count_query = count_query.where(Plan.is_active.is_(True))
    total, items = await paginate(
        db, query.order_by(Plan.id), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{plan_id}", response_model=PlanRead)
async def get_plan(plan_id: int, db: DbSession, _: Staff) -> Plan:
    return await _get_plan_or_404(db, plan_id)


@router.patch("/{plan_id}", response_model=PlanRead)
async def update_plan(plan_id: int, payload: PlanUpdate, db: DbSession, _: AdminUser) -> Plan:
    plan = await _get_plan_or_404(db, plan_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("name"):
        updates["name"] = updates["name"].strip()
        await _ensure_name_available(db, updates["name"], exclude_id=plan.id)
    for field, value in updates.items():
        setattr(plan, field, value)
    await db.commit()
    await db.refresh(plan)
    return plan


@router.delete("/{plan_id}", response_model=PlanRead)
async def deactivate_plan(
    plan_id: int, request: Request, db: DbSession, current: AdminUser
) -> Plan:
    """Soft-delete a plan: it stays readable for historical memberships."""
    plan = await _get_plan_or_404(db, plan_id)
    if plan.is_active:
        plan.is_active = False
        await db.commit()
        await db.refresh(plan)
        await audit_record(
            db,
            actor_id=current.id,
            action="plan.deactivated",
            entity_type="plan",
            entity_id=plan.id,
            request=request,
        )
    return plan
