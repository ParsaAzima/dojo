from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.models.enums import BookingStatus, Role
from app.models.gym_class import Booking
from app.models.user import User
from app.schemas.booking import BookingRead
from app.schemas.common import Page
from app.services.bookings import get_booking, set_booking_status
from app.services.pagination import paginate

router = APIRouter(prefix="/bookings", tags=["bookings"])

FrontDesk = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


async def _get_booking_or_404(db: AsyncSession, booking_id: int) -> Booking:
    booking = await get_booking(db, booking_id)
    if booking is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found"
        )
    return booking


def _require_booked(booking: Booking) -> None:
    if booking.status is not BookingStatus.BOOKED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only active bookings can change state (current: {booking.status})",
        )


@router.get("", response_model=Page[BookingRead])
async def list_bookings(
    db: DbSession,
    _: Staff,
    member_id: int | None = Query(default=None, gt=0),
    session_id: int | None = Query(default=None, gt=0),
    booking_status: Annotated[BookingStatus | None, Query(alias="status")] = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[BookingRead]:
    query = select(Booking)
    count_query = select(func.count()).select_from(Booking)
    filters = []
    if member_id is not None:
        filters.append(Booking.member_id == member_id)
    if session_id is not None:
        filters.append(Booking.session_id == session_id)
    if booking_status is not None:
        filters.append(Booking.status == booking_status)
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db, query.order_by(Booking.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.post("/{booking_id}/cancel", response_model=BookingRead)
async def cancel_booking(booking_id: int, db: DbSession, _: FrontDesk) -> Booking:
    booking = await _get_booking_or_404(db, booking_id)
    _require_booked(booking)
    return await set_booking_status(db, booking, BookingStatus.CANCELLED)


@router.post("/{booking_id}/attend", response_model=BookingRead)
async def mark_attended(booking_id: int, db: DbSession, _: Staff) -> Booking:
    booking = await _get_booking_or_404(db, booking_id)
    _require_booked(booking)
    return await set_booking_status(db, booking, BookingStatus.ATTENDED)


@router.post("/{booking_id}/no-show", response_model=BookingRead)
async def mark_no_show(booking_id: int, db: DbSession, _: Staff) -> Booking:
    booking = await _get_booking_or_404(db, booking_id)
    _require_booked(booking)
    return await set_booking_status(db, booking, BookingStatus.NO_SHOW)
