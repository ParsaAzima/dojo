from datetime import date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.models.enums import PrivateSessionStatus, Role
from app.models.member import Member
from app.models.private_session import PrivateSession, TrainerAvailability
from app.models.user import User
from app.schemas.common import Page
from app.schemas.private_session import (
    PrivateSessionCreate,
    PrivateSessionRead,
    TrainerAvailabilityCreate,
    TrainerAvailabilityRead,
)
from app.services.pagination import paginate
from app.services.private_sessions import (
    PrivateSessionConflict,
    PrivateSessionError,
    create_private_session,
    set_private_session_status,
)

router = APIRouter(prefix="/private-sessions", tags=["private sessions"])
trainer_router = APIRouter(prefix="/trainers", tags=["trainers"])

Manager = Annotated[User, Depends(require_roles(Role.ADMIN, Role.TRAINER))]
FrontDesk = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


async def _get_trainer_or_404(db: AsyncSession, trainer_id: int) -> User:
    trainer = await db.get(User, trainer_id)
    if trainer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Trainer not found"
        )
    if trainer.role not in (Role.TRAINER, Role.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The account is not a trainer",
        )
    return trainer


def _ensure_own_schedule(trainer_id: int, current: User) -> None:
    if current.role is Role.TRAINER and current.id != trainer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Trainers can only manage their own availability",
        )


@trainer_router.post(
    "/{trainer_id}/availability",
    response_model=TrainerAvailabilityRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_availability(
    trainer_id: int,
    payload: TrainerAvailabilityCreate,
    db: DbSession,
    current: Manager,
) -> TrainerAvailability:
    """Add a weekly window in which the trainer accepts 1:1 sessions."""
    await _get_trainer_or_404(db, trainer_id)
    _ensure_own_schedule(trainer_id, current)

    existing = await db.execute(
        select(TrainerAvailability.id).where(
            TrainerAvailability.trainer_id == trainer_id,
            TrainerAvailability.weekday == payload.weekday,
            TrainerAvailability.start_time == payload.start_time,
        )
    )
    if existing.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This availability window already exists",
        )

    slot = TrainerAvailability(trainer_id=trainer_id, **payload.model_dump())
    db.add(slot)
    await db.commit()
    await db.refresh(slot)
    return slot


@trainer_router.get(
    "/{trainer_id}/availability",
    response_model=list[TrainerAvailabilityRead],
)
async def list_availability(
    trainer_id: int, db: DbSession, _: Staff
) -> list[TrainerAvailability]:
    await _get_trainer_or_404(db, trainer_id)
    result = await db.execute(
        select(TrainerAvailability)
        .where(TrainerAvailability.trainer_id == trainer_id)
        .order_by(TrainerAvailability.weekday, TrainerAvailability.start_time)
    )
    return list(result.scalars().all())


@trainer_router.delete(
    "/{trainer_id}/availability/{slot_id}",
    response_model=TrainerAvailabilityRead,
)
async def remove_availability(
    trainer_id: int, slot_id: int, db: DbSession, current: Manager
) -> TrainerAvailability:
    await _get_trainer_or_404(db, trainer_id)
    _ensure_own_schedule(trainer_id, current)
    slot = await db.get(TrainerAvailability, slot_id)
    if slot is None or slot.trainer_id != trainer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Availability slot not found"
        )
    slot.is_active = False
    await db.commit()
    await db.refresh(slot)
    return slot


async def _get_private_session_or_404(
    db: AsyncSession, session_id: int
) -> PrivateSession:
    session = await db.get(PrivateSession, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Private session not found"
        )
    return session


@router.post("", response_model=PrivateSessionRead, status_code=status.HTTP_201_CREATED)
async def book_private_session(
    payload: PrivateSessionCreate, db: DbSession, _: FrontDesk
) -> PrivateSession:
    """Book a 1:1 session inside the trainer's published availability."""
    trainer = await _get_trainer_or_404(db, payload.trainer_id)
    member = await db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    try:
        session = await create_private_session(
            db,
            trainer=trainer,
            member=member,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
            room=payload.room,
            notes=payload.notes,
            price=payload.price,
        )
    except PrivateSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except PrivateSessionConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    return session


@router.get("", response_model=Page[PrivateSessionRead])
async def list_private_sessions(
    db: DbSession,
    _: Staff,
    trainer_id: int | None = Query(default=None, gt=0),
    member_id: int | None = Query(default=None, gt=0),
    session_status: Annotated[
        PrivateSessionStatus | None, Query(alias="status")
    ] = None,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[PrivateSessionRead]:
    query = select(PrivateSession)
    count_query = select(func.count()).select_from(PrivateSession)
    filters = []
    if trainer_id is not None:
        filters.append(PrivateSession.trainer_id == trainer_id)
    if member_id is not None:
        filters.append(PrivateSession.member_id == member_id)
    if session_status is not None:
        filters.append(PrivateSession.status == session_status)
    if from_date is not None:
        filters.append(
            PrivateSession.starts_at >= datetime.combine(from_date, time.min)
        )
    if to_date is not None:
        filters.append(
            PrivateSession.starts_at
            < datetime.combine(to_date + timedelta(days=1), time.min)
        )
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db,
        query.order_by(PrivateSession.starts_at, PrivateSession.id),
        count_query,
        skip=skip,
        limit=limit,
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/{session_id}", response_model=PrivateSessionRead)
async def get_private_session(
    session_id: int, db: DbSession, _: Staff
) -> PrivateSession:
    return await _get_private_session_or_404(db, session_id)


@router.post("/{session_id}/cancel", response_model=PrivateSessionRead)
async def cancel_private_session(
    session_id: int, db: DbSession, _: Staff
) -> PrivateSession:
    session = await _get_private_session_or_404(db, session_id)
    try:
        return await set_private_session_status(
            db, session, PrivateSessionStatus.CANCELLED
        )
    except PrivateSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.post("/{session_id}/complete", response_model=PrivateSessionRead)
async def complete_private_session(
    session_id: int, db: DbSession, _: Staff
) -> PrivateSession:
    session = await _get_private_session_or_404(db, session_id)
    try:
        return await set_private_session_status(
            db, session, PrivateSessionStatus.COMPLETED
        )
    except PrivateSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
