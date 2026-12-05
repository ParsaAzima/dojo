"""Turn weekly class templates into concrete future class sessions."""

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import utc_today, utcnow
from app.models.gym_class import ClassSession, ClassTemplate

# How far ahead new templates are expanded when created without an explicit date.
DEFAULT_HORIZON_WEEKS = 4


async def generate_sessions(
    db: AsyncSession, template: ClassTemplate, until: date | None = None
) -> list[ClassSession]:
    """Create the missing sessions for ``template`` up to ``until``.

    Only future occurrences are generated, sessions that already exist for the
    template are skipped, and past sessions are never created retroactively.
    """
    horizon = until or (utc_today() + timedelta(weeks=DEFAULT_HORIZON_WEEKS))
    if template.ends_on is not None:
        horizon = min(horizon, template.ends_on)

    start = max(template.starts_on, utc_today())
    if start > horizon:
        return []

    existing = set(
        (
            await db.execute(
                select(ClassSession.starts_at).where(
                    ClassSession.template_id == template.id
                )
            )
        )
        .scalars()
        .all()
    )

    now = utcnow()
    created: list[ClassSession] = []
    day = start
    while day <= horizon:
        if day.weekday() == template.weekday:
            starts_at = datetime.combine(day, template.start_time)
            if starts_at > now and starts_at not in existing:
                created.append(
                    ClassSession(
                        template_id=template.id,
                        name=template.name,
                        description=template.description,
                        trainer_id=template.trainer_id,
                        starts_at=starts_at,
                        ends_at=starts_at
                        + timedelta(minutes=template.duration_minutes),
                        capacity=template.capacity,
                        room=template.room,
                    )
                )
        day += timedelta(days=1)

    if created:
        db.add_all(created)
    template.last_generated_on = horizon
    await db.commit()

    for session in created:
        await db.refresh(session)
    return created


async def reload_template(db: AsyncSession, template_id: int) -> ClassTemplate:
    result = await db.execute(
        select(ClassTemplate)
        .where(ClassTemplate.id == template_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()
