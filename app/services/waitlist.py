"""Waitlist for full classes with automatic promotion."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.utils import utcnow
from app.models.enums import BookingStatus, MemberStatus, WaitlistStatus
from app.models.gym_class import Booking, ClassSession, WaitlistEntry
from app.models.member import Member
from app.notifications import templates
from app.services.bookings import (
    BookingConflict,
    BookingNotAllowed,
    get_member_booking,
    reload_booking,
)
from app.services.class_sessions import count_booked_seats
from app.services.notifications import choose_delivery, enqueue


async def _reload_entry(db: AsyncSession, entry_id: int) -> WaitlistEntry:
    result = await db.execute(
        select(WaitlistEntry)
        .where(WaitlistEntry.id == entry_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def get_waitlist_entry(
    db: AsyncSession, session_id: int, member_id: int
) -> WaitlistEntry | None:
    result = await db.execute(
        select(WaitlistEntry).where(
            WaitlistEntry.session_id == session_id,
            WaitlistEntry.member_id == member_id,
        )
    )
    return result.scalar_one_or_none()


async def join_waitlist(
    db: AsyncSession, session: ClassSession, member: Member
) -> WaitlistEntry:
    """Queue a member for a class that has no free seats."""
    if session.is_cancelled:
        raise BookingNotAllowed("Class has been cancelled")
    if session.starts_at <= utcnow():
        raise BookingNotAllowed("Cannot join the waitlist of a started class")
    if member.status is not MemberStatus.ACTIVE:
        raise BookingNotAllowed("Inactive members cannot join a waitlist")

    booking = await get_member_booking(db, session.id, member.id)
    if booking is not None and booking.status is BookingStatus.BOOKED:
        raise BookingConflict("Member already has a booking for this class")
    if await count_booked_seats(db, session.id) < session.capacity:
        raise BookingConflict("Class has free seats; book the member directly")

    entry = await get_waitlist_entry(db, session.id, member.id)
    if entry is not None:
        if entry.status is WaitlistStatus.WAITING:
            raise BookingConflict("Member is already on the waitlist")
        entry.status = WaitlistStatus.WAITING
        entry.promoted_at = None
    else:
        entry = WaitlistEntry(session_id=session.id, member_id=member.id)
        db.add(entry)

    await db.commit()
    return await _reload_entry(db, entry.id)


async def cancel_waitlist_entry(
    db: AsyncSession, entry: WaitlistEntry
) -> WaitlistEntry:
    entry.status = WaitlistStatus.CANCELLED
    await db.commit()
    return await _reload_entry(db, entry.id)


async def cancel_waitlist_for_session(db: AsyncSession, session: ClassSession) -> int:
    """Drop the queue when a class is cancelled."""
    cancelled = 0
    for entry in session.waitlist:
        if entry.status is WaitlistStatus.WAITING:
            entry.status = WaitlistStatus.CANCELLED
            cancelled += 1
    return cancelled


async def _notify_promotion(
    db: AsyncSession, session: ClassSession, member: Member
) -> None:
    recipient = choose_delivery(member)
    if recipient is None:
        return
    channel, address = recipient
    name = f"{member.first_name} {member.last_name}".strip()
    await enqueue(
        db,
        channel=channel,
        recipient=address,
        body=templates.waitlist_promoted(
            settings.club_name, name, session.name, session.starts_at
        ),
        subject=templates.waitlist_promoted_subject(settings.club_name, session.name),
        template="waitlist_promotion",
        member_id=member.id,
    )


async def promote_from_waitlist(db: AsyncSession, session_id: int) -> Booking | None:
    """Give a freed seat to the longest-waiting member, if any."""
    session = await db.get(ClassSession, session_id)
    if session is None or session.is_cancelled:
        return None
    if session.starts_at <= utcnow():
        return None
    if await count_booked_seats(db, session_id) >= session.capacity:
        return None

    result = await db.execute(
        select(WaitlistEntry)
        .where(
            WaitlistEntry.session_id == session_id,
            WaitlistEntry.status == WaitlistStatus.WAITING,
        )
        .order_by(WaitlistEntry.created_at, WaitlistEntry.id)
        .limit(1)
    )
    entry = result.scalar_one_or_none()
    if entry is None:
        return None

    booking = await get_member_booking(db, session_id, entry.member_id)
    if booking is None:
        booking = Booking(session_id=session_id, member_id=entry.member_id)
        db.add(booking)
    booking.status = BookingStatus.BOOKED
    booking.booked_at = utcnow()

    entry.status = WaitlistStatus.PROMOTED
    entry.promoted_at = utcnow()
    await db.commit()

    member = await db.get(Member, entry.member_id)
    if member is not None:
        await _notify_promotion(db, session, member)
    return await reload_booking(db, booking.id)
