"""Readiness checks: database connectivity and migration state."""

from pathlib import Path
from typing import Any

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = PROJECT_ROOT / "alembic.ini"


def head_revision() -> str | None:
    """The newest migration revision shipped with this build."""
    if not ALEMBIC_INI.exists():
        return None
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    return ScriptDirectory.from_config(config).get_current_head()


async def readiness_report(db: AsyncSession) -> dict[str, Any]:
    """Return a health payload; ``status`` is ``ready`` only when fully set up."""
    head = head_revision()
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:  # a broken database is the whole point of the check
        return {
            "status": "not_ready",
            "database": {"ok": False, "error": str(exc)[:200]},
            "migration": {"current": None, "head": head, "up_to_date": False},
        }

    current: str | None = None
    try:
        current = await db.scalar(text("SELECT version_num FROM alembic_version"))
    except Exception:
        await db.rollback()

    up_to_date = current is not None and head is not None and current == head
    return {
        "status": "ready" if up_to_date else "not_ready",
        "database": {"ok": True},
        "migration": {
            "current": current,
            "head": head,
            "up_to_date": up_to_date,
        },
    }
