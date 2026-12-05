"""Re-select a row after a commit so relationships and defaults are fresh."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base


async def reload_row[T: Base](db: AsyncSession, model: type[T], row_id: int) -> T:
    """Load ``model`` by primary key with ``populate_existing``.

    Service functions commit and then need the committed state (server defaults,
    ``onupdate`` timestamps, relationships) without relying on expiry rules.
    """
    # Base has no declared id attribute; every concrete model does.
    id_column = getattr(model, "id")  # noqa: B009
    result = await db.execute(
        select(model).where(id_column == row_id).execution_options(populate_existing=True)
    )
    return result.scalar_one()
