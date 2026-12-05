from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings


async def paginate(
    db: AsyncSession,
    query: Any,
    count_query: Any,
    *,
    skip: int,
    limit: int,
) -> tuple[int, list[Any]]:
    """Run a count query and a paginated select, returning ``(total, items)``.

    ``limit`` is clamped here as a last-resort guardrail even if an endpoint
    forgets to bound it.
    """
    total = (await db.execute(count_query)).scalar_one()
    safe_limit = max(1, min(limit, settings.max_page_size))
    rows = (await db.execute(query.offset(max(skip, 0)).limit(safe_limit))).scalars().all()
    return total, list(rows)
