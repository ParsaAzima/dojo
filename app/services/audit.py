from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def record(
    db: AsyncSession,
    *,
    actor_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | str,
    detail: str | None = None,
    request: Request | None = None,
) -> AuditLog:
    """Persist an audit entry for a sensitive action.

    The caller is expected to have persisted its own change first; auditing is a
    best-effort second step so a failed audit insert never rolls back user work.
    """
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        detail=detail[:255] if detail else None,
        ip_address=client_ip(request) if request is not None else None,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry
