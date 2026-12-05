from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.core.utils import utc_today
from app.models.enums import Role
from app.models.gym_class import ClassTemplate
from app.models.user import User
from app.schemas.class_template import (
    ClassTemplateCreate,
    ClassTemplateGenerateRead,
    ClassTemplateRead,
    ClassTemplateUpdate,
)
from app.schemas.common import Page
from app.services.pagination import paginate
from app.services.recurring_classes import generate_sessions, reload_template

router = APIRouter(prefix="/class-templates", tags=["class-templates"])

Manager = Annotated[User, Depends(require_roles(Role.ADMIN, Role.TRAINER))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


async def _get_template_or_404(db: AsyncSession, template_id: int) -> ClassTemplate:
    template = await db.get(ClassTemplate, template_id)
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Class template not found"
        )
    return template


async def _ensure_trainer(db: AsyncSession, trainer_id: int | None) -> None:
    if trainer_id is None:
        return
    trainer = await db.get(User, trainer_id)
    if trainer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Trainer not found"
        )
    if trainer.role not in (Role.TRAINER, Role.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assigned trainer must be a trainer or admin account",
        )


@router.post("", response_model=ClassTemplateRead, status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: ClassTemplateCreate, db: DbSession, _: Manager
) -> ClassTemplate:
    """Create a weekly schedule and immediately fill the next few weeks."""
    await _ensure_trainer(db, payload.trainer_id)
    data = payload.model_dump()
    data["starts_on"] = data["starts_on"] or utc_today()
    template = ClassTemplate(**data)
    db.add(template)
    await db.commit()
    await generate_sessions(db, template)
    return await reload_template(db, template.id)


@router.get("", response_model=Page[ClassTemplateRead])
async def list_templates(
    db: DbSession,
    _: Staff,
    is_active: bool | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[ClassTemplateRead]:
    query = select(ClassTemplate)
    count_query = select(func.count()).select_from(ClassTemplate)
    if is_active is not None:
        query = query.where(ClassTemplate.is_active.is_(is_active))
        count_query = count_query.where(ClassTemplate.is_active.is_(is_active))

    total, items = await paginate(
        db,
        query.order_by(ClassTemplate.weekday, ClassTemplate.start_time, ClassTemplate.id),
        count_query,
        skip=skip,
        limit=limit,
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{template_id}", response_model=ClassTemplateRead)
async def get_template(
    template_id: int, db: DbSession, _: Staff
) -> ClassTemplate:
    return await _get_template_or_404(db, template_id)


@router.patch("/{template_id}", response_model=ClassTemplateRead)
async def update_template(
    template_id: int, payload: ClassTemplateUpdate, db: DbSession, _: Manager
) -> ClassTemplate:
    template = await _get_template_or_404(db, template_id)
    updates = payload.model_dump(exclude_unset=True)
    if "trainer_id" in updates:
        await _ensure_trainer(db, updates["trainer_id"])

    ends_on = updates.get("ends_on", template.ends_on)
    if ends_on is not None and ends_on < template.starts_on:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ends_on must be on or after starts_on",
        )

    for field, value in updates.items():
        setattr(template, field, value)
    await db.commit()
    return await reload_template(db, template.id)


@router.post("/{template_id}/generate", response_model=ClassTemplateGenerateRead)
async def generate(
    template_id: int,
    db: DbSession,
    _: Manager,
    until: Annotated[date | None, Query(description="Generate through this date")] = None,
) -> ClassTemplateGenerateRead:
    """Expand an existing template into sessions up to ``until``."""
    template = await _get_template_or_404(db, template_id)
    if not template.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive templates do not generate new sessions",
        )
    created = await generate_sessions(db, template, until=until)
    return ClassTemplateGenerateRead(
        created=len(created), session_ids=[session.id for session in created]
    )


@router.delete("/{template_id}", response_model=ClassTemplateRead)
async def deactivate_template(
    template_id: int, db: DbSession, _: Manager
) -> ClassTemplate:
    """Stop future generation; already generated sessions are kept."""
    template = await _get_template_or_404(db, template_id)
    template.is_active = False
    await db.commit()
    return await reload_template(db, template.id)
