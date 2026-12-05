from sqlalchemy.ext.asyncio import AsyncSession


async def paginate(
    db: AsyncSession,
    query,
    count_query,
    *,
    skip: int,
    limit: int,
) -> tuple[int, list]:
    """Run a count query and a paginated select, returning ``(total, items)``."""
    total = (await db.execute(count_query)).scalar_one()
    rows = (await db.execute(query.offset(skip).limit(limit))).scalars().all()
    return total, list(rows)
