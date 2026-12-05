from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.models.enums import NotificationChannel, NotificationStatus, Role
from app.models.notification import Notification
from app.models.user import User
from app.schemas.common import Page
from app.schemas.notification import NotificationRead, NotificationRunReport
from app.services.audit import record as audit_record
from app.services.notifications import retry_notification, run_pipeline
from app.services.pagination import paginate

router = APIRouter(prefix="/notifications", tags=["notifications"])

FrontDesk = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]


async def _get_notification_or_404(
    db: AsyncSession, notification_id: int
) -> Notification:
    notification = await db.get(Notification, notification_id)
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found"
        )
    return notification


@router.get("", response_model=Page[NotificationRead])
async def list_notifications(
    db: DbSession,
    _: FrontDesk,
    member_id: int | None = Query(default=None, gt=0),
    notification_status: Annotated[
        NotificationStatus | None, Query(alias="status")
    ] = None,
    channel: Annotated[NotificationChannel | None, Query()] = None,
    template: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[NotificationRead]:
    query = select(Notification)
    count_query = select(func.count()).select_from(Notification)

    filters = []
    if member_id is not None:
        filters.append(Notification.member_id == member_id)
    if notification_status is not None:
        filters.append(Notification.status == notification_status)
    if channel is not None:
        filters.append(Notification.channel == channel)
    if template:
        filters.append(Notification.template == template)

    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db, query.order_by(Notification.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.post(
    "/run",
    response_model=NotificationRunReport,
    summary="Generate due reminders and deliver the outbox now",
)
async def run_notifications(
    request: Request, db: DbSession, current: AdminUser
) -> NotificationRunReport:
    """Manual trigger for operators; the worker usually does this on a timer."""
    report = await run_pipeline(db)
    await audit_record(
        db,
        actor_id=current.id,
        action="notification.run",
        entity_type="notification",
        entity_id="pipeline",
        detail=(
            f"reminders={report.membership_reminders + report.payment_reminders} "
            f"delivered={report.delivered} failed={report.failed}"
        ),
        request=request,
    )
    return NotificationRunReport(
        membership_reminders=report.membership_reminders,
        payment_reminders=report.payment_reminders,
        delivered=report.delivered,
        failed=report.failed,
    )


@router.get("/{notification_id}", response_model=NotificationRead)
async def get_notification(
    notification_id: int, db: DbSession, _: FrontDesk
) -> Notification:
    return await _get_notification_or_404(db, notification_id)


@router.post("/{notification_id}/retry", response_model=NotificationRead)
async def retry(
    notification_id: int, request: Request, db: DbSession, current: AdminUser
) -> Notification:
    notification = await _get_notification_or_404(db, notification_id)
    if notification.status is NotificationStatus.SENT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sent notifications cannot be retried",
        )

    notification = await retry_notification(db, notification)
    await audit_record(
        db,
        actor_id=current.id,
        action="notification.retry",
        entity_type="notification",
        entity_id=notification.id,
        request=request,
    )
    return notification
