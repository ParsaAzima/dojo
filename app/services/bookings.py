from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import BookingStatus
from app.models.gym_class import Booking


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
    await db.commit()
    return await reload_booking(db, booking.id)
