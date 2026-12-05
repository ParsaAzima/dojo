from datetime import date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.core.utils import utcnow
from app.models.enums import BookingStatus, Role
from app.models.gym_class import Booking, ClassSession, WaitlistEntry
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
from app.schemas.waitlist import WaitlistRead
from app.services.audit import record as audit_record
from app.services.bookings import (
    BookingConflict,
    BookingNotAllowed,
    book_into_session,
)
from app.services.branches import (
    BranchError,
    can_access_branch,
    resolve_branch_id,
    scoped_branch_id,
)
from app.services.class_sessions import count_booked_seats
from app.services.pagination import paginate
from app.services.reload import reload_row
from app.services.waitlist import (
    cancel_waitlist_entry,
    cancel_waitlist_for_session,
    join_waitlist,
    promote_from_waitlist,
)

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
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trainer not found")
    if trainer.role not in (Role.TRAINER, Role.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assigned trainer must be a trainer or admin account",
        )


@router.post("", response_model=ClassSessionRead, status_code=status.HTTP_201_CREATED)
async def create_class(
    payload: ClassSessionCreate, db: DbSession, current: Manager
) -> ClassSessionRead:
    await _ensure_trainer(db, payload.trainer_id)
    try:
        branch_id = await resolve_branch_id(db, current, payload.branch_id)
    except BranchError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    payload = payload.model_copy(update={"branch_id": branch_id})
    session = ClassSession(**payload.model_dump())
    db.add(session)
    await db.commit()
    return _to_read(await reload_row(db, ClassSession, session.id))


@router.get("", response_model=Page[ClassSessionRead])
async def list_classes(
    db: DbSession,
    current: Staff,
    upcoming: bool = Query(default=False, description="Only classes starting in the future"),
    trainer_id: int | None = Query(default=None, gt=0),
    branch_id: int | None = Query(default=None, gt=0),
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
    scoped = scoped_branch_id(current)
    if scoped is not None:
        filters.append(ClassSession.branch_id == scoped)
    elif branch_id is not None:
        filters.append(ClassSession.branch_id == branch_id)

    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db,
        query.order_by(ClassSession.starts_at, ClassSession.id),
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

    previous_capacity = session.capacity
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
    if session.capacity > previous_capacity:
        await promote_from_waitlist(db, session.id)
    return _to_read(await reload_row(db, ClassSession, session.id))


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
        await cancel_waitlist_for_session(db, session)
        await db.commit()
        await audit_record(
            db,
            actor_id=current.id,
            action="class.cancel",
            entity_type="class",
            entity_id=session.id,
            request=request,
        )
    return _to_read(await reload_row(db, ClassSession, session.id))


@router.get("/{session_id}/bookings", response_model=Page[BookingRead])
async def list_class_bookings(
    session_id: int,
    db: DbSession,
    _: Staff,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[BookingRead]:
    await _get_session_or_404(db, session_id)
    query = select(Booking).where(Booking.session_id == session_id).order_by(Booking.id)
    count_query = select(func.count()).select_from(Booking).where(Booking.session_id == session_id)
    total, items = await paginate(db, query, count_query, skip=skip, limit=limit)
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.post(
    "/{session_id}/bookings",
    response_model=BookingRead,
    status_code=status.HTTP_201_CREATED,
)
async def book_member(
    session_id: int, payload: BookingCreate, db: DbSession, current: FrontDesk
) -> Booking:
    session = await _get_session_or_404(db, session_id)
    member = await db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if not can_access_branch(current, member.branch_id) or not can_access_branch(
        current, session.branch_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Member and class belong to another branch",
        )

    try:
        return await book_into_session(db, session, member)
    except BookingNotAllowed as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except BookingConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/{session_id}/waitlist", response_model=Page[WaitlistRead])
async def list_waitlist(
    session_id: int,
    db: DbSession,
    _: Staff,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[WaitlistRead]:
    await _get_session_or_404(db, session_id)
    query = (
        select(WaitlistEntry)
        .where(WaitlistEntry.session_id == session_id)
        .order_by(WaitlistEntry.created_at, WaitlistEntry.id)
    )
    count_query = (
        select(func.count())
        .select_from(WaitlistEntry)
        .where(WaitlistEntry.session_id == session_id)
    )
    total, items = await paginate(db, query, count_query, skip=skip, limit=limit)
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.post(
    "/{session_id}/waitlist",
    response_model=WaitlistRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_to_waitlist(
    session_id: int, payload: BookingCreate, db: DbSession, _: FrontDesk
) -> WaitlistEntry:
    """Queue a member for a class that is already full."""
    session = await _get_session_or_404(db, session_id)
    member = await db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    try:
        return await join_waitlist(db, session, member)
    except BookingNotAllowed as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except BookingConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.delete("/{session_id}/waitlist/{entry_id}", response_model=WaitlistRead)
async def remove_from_waitlist(
    session_id: int, entry_id: int, db: DbSession, _: FrontDesk
) -> WaitlistEntry:
    entry = await db.get(WaitlistEntry, entry_id)
    if entry is None or entry.session_id != session_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Waitlist entry not found"
        )
    return await cancel_waitlist_entry(db, entry)
