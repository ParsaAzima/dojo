from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core.deps import DbSession, require_roles
from app.models.audit_log import AuditLog
from app.models.enums import Role
from app.models.user import User
from app.schemas.audit import AuditLogRead
from app.schemas.common import Page
from app.services.pagination import paginate

router = APIRouter(prefix="/audit-logs", tags=["audit"])

AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]


@router.get("", response_model=Page[AuditLogRead])
async def list_audit_logs(
    db: DbSession,
    _: AdminUser,
    action: str | None = Query(default=None, description="Exact action name"),
    entity_type: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    actor_id: int | None = Query(default=None, gt=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[AuditLogRead]:
    query = select(AuditLog)
    count_query = select(func.count()).select_from(AuditLog)

    filters = []
    if action:
        filters.append(AuditLog.action == action)
    if entity_type:
        filters.append(AuditLog.entity_type == entity_type)
    if entity_id:
        filters.append(AuditLog.entity_id == entity_id)
    if actor_id is not None:
        filters.append(AuditLog.actor_id == actor_id)

    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db, query.order_by(AuditLog.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)
