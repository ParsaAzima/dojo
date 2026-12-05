from app.db.base import Base
from app.db.session import engine


async def init_db() -> None:
    """Create tables that do not exist yet.

    Convenience for local development and tests. Production deployments must
    use Alembic migrations (``alembic upgrade head``).
    """
    # Importing models registers their tables on Base.metadata.
    import app.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
