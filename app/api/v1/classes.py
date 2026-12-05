from datetime import date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.core.utils import utcnow
from app.models.enums import BookingStatus, MemberStatus, Role
from app.models.gym_class import Booking, ClassSession
from app.models.member import Member
from app.models.user import User
from app.schemas.booking import (
    BookingCreate,
    BookingRead,
    ClassSessionCreate,
    ClassSessionRead,
    ClassSessionUpdate,
)
from app.schemas.common import Page
from app.services.audit import record as audit_record
from app.services.bookings import get_member_booking, reload_booking
from app.services.class_sessions import count_booked_seats, reload_session
from app.services.pagination import paginate

router = APIRouter(prefix="/classes", tags=["classes"])

Manager = Annotated[User, Depends(require_roles(Role.ADMIN, Role.TRAINER))]
FrontDesk = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


def _to_read(session: ClassSession) -> ClassSessionRead:
    booked = sum(
        1
        for booking in session.bookings
        if booking.status in (BookingStatus.BOOKED, BookingStatus.ATTENDED)
    )
    read = ClassSessionRead.model_validate(session)
    read.booked_count = booked
    read.available_spots = max(session.capacity - booked, 0)
    return read


async def _get_session_or_404(db: AsyncSession, session_id: int) -> ClassSession:
    session = await db.get(ClassSession, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")
    return session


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


@router.post("", response_model=ClassSessionRead, status_code=status.HTTP_201_CREATED)
async def create_class(payload: ClassSessionCreate, db: DbSession, _: Manager) -> ClassSessionRead:
    await _ensure_trainer(db, payload.trainer_id)
    session = ClassSession(**payload.model_dump())
    db.add(session)
    await db.commit()
    return _to_read(await reload_session(db, session.id))


@router.get("", response_model=Page[ClassSessionRead])
async def list_classes(
    db: DbSession,
    _: Staff,
    upcoming: bool = Query(default=False, description="Only classes starting in the future"),
    trainer_id: int | None = Query(default=None, gt=0),
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    include_cancelled: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[ClassSessionRead]:
    query = select(ClassSession)
    count_query = select(func.count()).select_from(ClassSession)

    filters = []
    if upcoming:
        filters.append(ClassSession.starts_at >= utcnow())
    if trainer_id is not None:
        filters.append(ClassSession.trainer_id == trainer_id)
    if from_date is not None:
        filters.append(ClassSession.starts_at >= datetime.combine(from_date, time.min))
    if to_date is not None:
        upper = datetime.combine(to_date + timedelta(days=1), time.min)
        filters.append(ClassSession.starts_at < upper)
    if not include_cancelled:
        filters.append(ClassSession.is_cancelled.is_(False))

    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db,
        query.order_by(ClassSession.starts_at),
        count_query,
        skip=skip,
        limit=limit,
    )
    return Page(
        items=[_to_read(session) for session in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{session_id}", response_model=ClassSessionRead)
async def get_class(session_id: int, db: DbSession, _: Staff) -> ClassSessionRead:
    return _to_read(await _get_session_or_404(db, session_id))


@router.patch("/{session_id}", response_model=ClassSessionRead)
async def update_class(
    session_id: int, payload: ClassSessionUpdate, db: DbSession, _: Manager
) -> ClassSessionRead:
    session = await _get_session_or_404(db, session_id)
    updates = payload.model_dump(exclude_unset=True)

    if "trainer_id" in updates:
        await _ensure_trainer(db, updates["trainer_id"])

    starts_at = updates.get("starts_at", session.starts_at)
    ends_at = updates.get("ends_at", session.ends_at)
    if ends_at <= starts_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ends_at must be after starts_at",
        )

    if updates.get("capacity") is not None:
        booked = await count_booked_seats(db, session.id)
        if updates["capacity"] < booked:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Capacity cannot be lower than the {booked} booked seats",
            )

    for field, value in updates.items():
        setattr(session, field, value)
    await db.commit()
    return _to_read(await reload_session(db, session.id))


@router.delete("/{session_id}", response_model=ClassSessionRead)
async def cancel_class(
    session_id: int, request: Request, db: DbSession, current: Manager
) -> ClassSessionRead:
    """Cancel a class and release every active booking on it."""
    session = await _get_session_or_404(db, session_id)
    if not session.is_cancelled:
        session.is_cancelled = True
        for booking in session.bookings:
            if booking.status is BookingStatus.BOOKED:
                booking.status = BookingStatus.CANCELLED
        await db.commit()
        await audit_record(
            db,
            actor_id=current.id,
            action="class.cancel",
            entity_type="class",
            entity_id=session.id,
            request=request,
        )
    return _to_read(await reload_session(db, session.id))


@router.get("/{session_id}/bookings", response_model=list[BookingRead])
async def list_class_bookings(
    session_id: int, db: DbSession, _: Staff
) -> list[Booking]:
    await _get_session_or_404(db, session_id)
    result = await db.execute(
        select(Booking).where(Booking.session_id == session_id).order_by(Booking.id)
    )
    return list(result.scalars().all())


@router.post(
    "/{session_id}/bookings",
    response_model=BookingRead,
    status_code=status.HTTP_201_CREATED,
)
async def book_member(
    session_id: int, payload: BookingCreate, db: DbSession, _: FrontDesk
) -> Booking:
    session = await _get_session_or_404(db, session_id)
    if session.is_cancelled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Class has been cancelled"
        )
    if session.starts_at <= utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot book a class that has already started",
        )

    member = await db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if member.status is not MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive members cannot be booked into classes",
        )

    existing = await get_member_booking(db, session.id, member.id)
    if existing is not None and existing.status in (
        BookingStatus.BOOKED,
        BookingStatus.ATTENDED,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Member already has a booking for this class",
        )

    booked = await count_booked_seats(db, session.id)
    if booked >= session.capacity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Class is full"
        )

    if existing is not None:  # re-book a previously cancelled booking
        existing.status = BookingStatus.BOOKED
        existing.booked_at = utcnow()
        booking = existing
    else:
        booking = Booking(session_id=session.id, member_id=member.id)
        db.add(booking)

    await db.commit()
    return await reload_booking(db, booking.id)
