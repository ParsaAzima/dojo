from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import utcnow
from app.models.enums import BookingStatus, MemberStatus
from app.models.gym_class import Booking, ClassSession
from app.models.member import Member
from app.services.class_sessions import count_booked_seats


class BookingNotAllowed(Exception):
    """The booking violates a business rule (HTTP 400)."""


class BookingConflict(Exception):
    """The booking clashes with existing state (HTTP 409)."""


async def get_booking(db: AsyncSession, booking_id: int) -> Booking | None:
    return await db.get(Booking, booking_id)


async def get_member_booking(
    db: AsyncSession, session_id: int, member_id: int
) -> Booking | None:
    result = await db.execute(
        select(Booking).where(
            Booking.session_id == session_id, Booking.member_id == member_id
        )
    )
    return result.scalar_one_or_none()


async def reload_booking(db: AsyncSession, booking_id: int) -> Booking:
    result = await db.execute(
        select(Booking)
        .where(Booking.id == booking_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def set_booking_status(
    db: AsyncSession, booking: Booking, new_status: BookingStatus
) -> Booking:
    booking.status = new_status
    session_id = booking.session_id
    await db.commit()
    if new_status is BookingStatus.CANCELLED:
        # A freed seat goes to the longest-waiting member, if there is one.
        from app.services.waitlist import promote_from_waitlist

        booking = await reload_booking(db, booking.id)
        await promote_from_waitlist(db, session_id)
        return booking
    return await reload_booking(db, booking.id)


async def book_into_session(
    db: AsyncSession, session: ClassSession, member: Member
) -> Booking:
    """Validate the class/member rules and create or revive a booking."""
    if session.is_cancelled:
        raise BookingNotAllowed("Class has been cancelled")
    if session.starts_at <= utcnow():
        raise BookingNotAllowed("Cannot book a class that has already started")
    if member.status is not MemberStatus.ACTIVE:
        raise BookingNotAllowed("Inactive members cannot be booked into classes")

    existing = await get_member_booking(db, session.id, member.id)
    if existing is not None and existing.status in (
        BookingStatus.BOOKED,
        BookingStatus.ATTENDED,
    ):
        raise BookingConflict("Member already has a booking for this class")

    if await count_booked_seats(db, session.id) >= session.capacity:
        raise BookingConflict("Class is full")

    if existing is not None:  # re-book a previously cancelled booking
        existing.status = BookingStatus.BOOKED
        existing.booked_at = utcnow()
        booking = existing
    else:
        booking = Booking(session_id=session.id, member_id=member.id)
        db.add(booking)

    await db.commit()
    return await reload_booking(db, booking.id)
