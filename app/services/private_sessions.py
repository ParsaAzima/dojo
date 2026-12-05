from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import utcnow
from app.models.enums import MemberStatus, PrivateSessionStatus
from app.models.member import Member
from app.models.private_session import PrivateSession, TrainerAvailability
from app.models.user import User


class PrivateSessionError(Exception):
    """The private session violates a scheduling rule (HTTP 400)."""


class PrivateSessionConflict(Exception):
    """The private session clashes with an existing booking (HTTP 409)."""


async def reload_private_session(db: AsyncSession, session_id: int) -> PrivateSession:
    result = await db.execute(
        select(PrivateSession)
        .where(PrivateSession.id == session_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def find_availability(
    db: AsyncSession, trainer_id: int, starts_at: datetime, ends_at: datetime
) -> TrainerAvailability | None:
    """The trainer's weekly window that fully covers the requested slot."""
    if ends_at.date() != starts_at.date():
        return None
    result = await db.execute(
        select(TrainerAvailability)
        .where(
            TrainerAvailability.trainer_id == trainer_id,
            TrainerAvailability.weekday == starts_at.weekday(),
            TrainerAvailability.is_active.is_(True),
            TrainerAvailability.start_time <= starts_at.time(),
            TrainerAvailability.end_time >= ends_at.time(),
        )
        .limit(1)
    )
    return result.scalar_one_or_none()


async def find_overlapping_session(
    db: AsyncSession,
    trainer_id: int,
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_id: int | None = None,
) -> PrivateSession | None:
    query = select(PrivateSession).where(
        PrivateSession.trainer_id == trainer_id,
        PrivateSession.status == PrivateSessionStatus.SCHEDULED,
        PrivateSession.starts_at < ends_at,
        PrivateSession.ends_at > starts_at,
    )
    if exclude_id is not None:
        query = query.where(PrivateSession.id != exclude_id)
    result = await db.execute(query.limit(1))
    return result.scalar_one_or_none()


async def create_private_session(
    db: AsyncSession,
    *,
    trainer: User,
    member: Member,
    starts_at: datetime,
    ends_at: datetime,
    room: str | None = None,
    notes: str | None = None,
    price: Decimal | None = None,
) -> PrivateSession:
    if ends_at <= starts_at:
        raise PrivateSessionError("ends_at must be after starts_at")
    if starts_at <= utcnow():
        raise PrivateSessionError("A private session must start in the future")
    if member.status is not MemberStatus.ACTIVE:
        raise PrivateSessionError("Inactive members cannot book private sessions")

    availability = await find_availability(db, trainer.id, starts_at, ends_at)
    if availability is None:
        raise PrivateSessionError(
            "The requested time is outside the trainer's available hours"
        )

    overlap = await find_overlapping_session(db, trainer.id, starts_at, ends_at)
    if overlap is not None:
        raise PrivateSessionConflict("The trainer already has a session at this time")

    session = PrivateSession(
        trainer_id=trainer.id,
        member_id=member.id,
        starts_at=starts_at,
        ends_at=ends_at,
        room=room,
        notes=notes,
        price=price,
    )
    db.add(session)
    await db.commit()
    return await reload_private_session(db, session.id)


async def set_private_session_status(
    db: AsyncSession, session: PrivateSession, new_status: PrivateSessionStatus
) -> PrivateSession:
    if session.status is not PrivateSessionStatus.SCHEDULED:
        raise PrivateSessionError(
            f"Only scheduled sessions can be changed (current: {session.status})"
        )
    session.status = new_status
    await db.commit()
    return await reload_private_session(db, session.id)
