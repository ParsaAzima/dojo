from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import BookingStatus
from app.models.gym_class import Booking, ClassSession

# Bookings in these states consume a seat in the class.
OCCUPYING_STATUSES = (BookingStatus.BOOKED, BookingStatus.ATTENDED)


async def count_booked_seats(db: AsyncSession, session_id: int) -> int:
    result = await db.execute(
        select(func.count())
        .select_from(Booking)
        .where(
            Booking.session_id == session_id,
            Booking.status.in_(OCCUPYING_STATUSES),
        )
    )
    return result.scalar_one()


async def reload_session(db: AsyncSession, session_id: int) -> ClassSession:
    result = await db.execute(
        select(ClassSession)
        .where(ClassSession.id == session_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()
