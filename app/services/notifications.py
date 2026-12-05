"""Notification outbox: scheduling, idempotency and delivery.

Request handlers only enqueue rows. A worker (``app.workers.notifications``)
calls :func:`run_pipeline` on an interval so provider latency and failures never
affect API response times.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.utils import utc_today, utcnow
from app.models.checkin import CheckIn
from app.models.enums import (
    MembershipStatus,
    MemberStatus,
    NotificationChannel,
    NotificationStatus,
    PaymentStatus,
)
from app.models.member import Member
from app.models.membership import Membership
from app.models.notification import Notification
from app.models.payment import Payment
from app.notifications import OutgoingMessage, get_sender, templates
from app.notifications.base import NotificationError
from app.services.memberships import expire_stale_memberships


@dataclass
class DeliveryReport:
    processed: int = 0
    sent: int = 0
    failed: int = 0


@dataclass
class PipelineReport:
    membership_reminders: int = 0
    payment_reminders: int = 0
    delivered: int = 0
    failed: int = 0


def choose_delivery(member: Member) -> tuple[NotificationChannel, str] | None:
    """Pick the first available channel from the configured priority list."""
    for raw_channel in settings.notification_channel_priority:
        try:
            channel = NotificationChannel(str(raw_channel).strip().lower())
        except ValueError:
            continue
        if channel is NotificationChannel.SMS and member.phone:
            return channel, member.phone
        if channel is NotificationChannel.EMAIL and member.email:
            return channel, member.email
    return None


async def enqueue(
    db: AsyncSession,
    *,
    channel: NotificationChannel,
    recipient: str,
    body: str,
    template: str,
    member_id: int | None = None,
    subject: str | None = None,
    scheduled_at: datetime | None = None,
    dedupe_key: str | None = None,
) -> Notification | None:
    """Insert an outbox row.

    Returns ``None`` when notifications are disabled or when ``dedupe_key`` is
    already present, which makes scheduled generation idempotent.
    """
    if not settings.notifications_enabled:
        return None

    if dedupe_key is not None:
        existing = await db.execute(
            select(Notification.id).where(Notification.dedupe_key == dedupe_key)
        )
        if existing.scalar_one_or_none() is not None:
            return None

    notification = Notification(
        member_id=member_id,
        channel=channel,
        recipient=recipient,
        subject=subject,
        body=body,
        template=template,
        scheduled_at=scheduled_at or utcnow(),
        dedupe_key=dedupe_key,
    )
    db.add(notification)
    try:
        await db.commit()
    except IntegrityError:
        # Another worker inserted the same dedupe key first.
        await db.rollback()
        return None
    await db.refresh(notification)
    return notification


async def enqueue_membership_reminders(
    db: AsyncSession, today: date | None = None
) -> int:
    """Queue one reminder per active membership for each configured window."""
    if not settings.notifications_enabled:
        return 0

    await expire_stale_memberships(db)
    today = today or utc_today()
    windows = {
        today + timedelta(days=days): days
        for days in sorted({int(value) for value in settings.reminder_days_before_expiry})
        if days > 0
    }
    if not windows:
        return 0

    result = await db.execute(
        select(Membership).where(
            Membership.status.in_((MembershipStatus.ACTIVE, MembershipStatus.FROZEN)),
            Membership.end_date.in_(list(windows)),
        )
    )

    created = 0
    for membership in result.scalars().all():
        member = membership.member
        if member.status is not MemberStatus.ACTIVE:
            continue
        delivery = choose_delivery(member)
        if delivery is None:
            continue

        channel, recipient = delivery
        days_left = windows[membership.end_date]
        notification = await enqueue(
            db,
            channel=channel,
            recipient=recipient,
            body=templates.membership_expiry(
                settings.club_name, member.full_name, days_left, membership.end_date
            ),
            subject=(
                templates.membership_expiry_subject(settings.club_name, days_left)
                if channel is NotificationChannel.EMAIL
                else None
            ),
            template="membership_expiry",
            member_id=member.id,
            dedupe_key=f"membership-expiry:{membership.id}:{days_left}",
        )
        if notification is not None:
            created += 1
    return created


async def enqueue_payment_reminders(db: AsyncSession) -> int:
    """Queue a single reminder for each pending payment older than the threshold."""
    if not settings.notifications_enabled:
        return 0

    cutoff = utcnow() - timedelta(days=settings.payment_reminder_after_days)
    result = await db.execute(
        select(Payment).where(
            Payment.status == PaymentStatus.PENDING,
            Payment.created_at <= cutoff,
        )
    )

    created = 0
    for payment in result.scalars().all():
        member = payment.member
        if member.status is not MemberStatus.ACTIVE:
            continue
        delivery = choose_delivery(member)
        if delivery is None:
            continue

        channel, recipient = delivery
        notification = await enqueue(
            db,
            channel=channel,
            recipient=recipient,
            body=templates.payment_pending(
                settings.club_name, member.full_name, payment.id, payment.amount
            ),
            subject=(
                templates.payment_pending_subject(settings.club_name)
                if channel is NotificationChannel.EMAIL
                else None
            ),
            template="payment_pending",
            member_id=member.id,
            dedupe_key=f"payment-pending:{payment.id}",
        )
        if notification is not None:
            created += 1
    return created


async def enqueue_welcome_after_first_checkin(
    db: AsyncSession, member: Member
) -> Notification | None:
    """Send a welcome message exactly once, after the member's first visit."""
    if not settings.welcome_message_enabled or not settings.notifications_enabled:
        return None

    checkins = await db.execute(
        select(func.count()).select_from(CheckIn).where(CheckIn.member_id == member.id)
    )
    if checkins.scalar_one() != 1:
        return None

    delivery = choose_delivery(member)
    if delivery is None:
        return None

    channel, recipient = delivery
    return await enqueue(
        db,
        channel=channel,
        recipient=recipient,
        body=templates.welcome(settings.club_name, member.full_name),
        subject=(
            templates.welcome_subject(settings.club_name)
            if channel is NotificationChannel.EMAIL
            else None
        ),
        template="welcome",
        member_id=member.id,
        dedupe_key=f"welcome:{member.id}",
    )


async def deliver_pending(
    db: AsyncSession, *, limit: int | None = None, now: datetime | None = None
) -> DeliveryReport:
    """Send due outbox rows, recording success or failure on each row."""
    report = DeliveryReport()
    if not settings.notifications_enabled:
        return report

    now = now or utcnow()
    batch_size = limit or settings.notification_dispatch_batch_size
    result = await db.execute(
        select(Notification)
        .where(
            Notification.status == NotificationStatus.PENDING,
            Notification.scheduled_at <= now,
        )
        .order_by(Notification.scheduled_at, Notification.id)
        .limit(batch_size)
    )

    for notification in result.scalars().all():
        report.processed += 1
        message = OutgoingMessage(
            channel=notification.channel,
            recipient=notification.recipient,
            subject=notification.subject,
            body=notification.body,
        )
        try:
            send_result = await get_sender(notification.channel).send(message)
        except NotificationError as exc:
            report.failed += 1
            notification.attempts += 1
            notification.last_error = str(exc)[:500]
            if notification.attempts >= settings.notification_max_attempts:
                notification.status = NotificationStatus.FAILED
            else:
                notification.scheduled_at = now + timedelta(
                    minutes=settings.notification_retry_minutes * notification.attempts
                )
        except Exception as exc:  # a provider bug must never kill the worker
            report.failed += 1
            notification.attempts += 1
            notification.last_error = f"Unexpected error: {exc}"[:500]
            if notification.attempts >= settings.notification_max_attempts:
                notification.status = NotificationStatus.FAILED
            else:
                notification.scheduled_at = now + timedelta(
                    minutes=settings.notification_retry_minutes * notification.attempts
                )
        else:
            report.sent += 1
            notification.attempts += 1
            notification.status = NotificationStatus.SENT
            notification.sent_at = now
            notification.provider_message_id = send_result.provider_message_id
            notification.last_error = None
        await db.commit()

    return report


async def retry_notification(
    db: AsyncSession, notification: Notification
) -> Notification:
    """Put a failed or stuck notification back in the queue."""
    notification.status = NotificationStatus.PENDING
    notification.attempts = 0
    notification.last_error = None
    notification.scheduled_at = utcnow()
    await db.commit()
    await db.refresh(notification)
    return notification


async def run_pipeline(db: AsyncSession) -> PipelineReport:
    """Generate all due reminders, then deliver the outbox."""
    report = PipelineReport()
    report.membership_reminders = await enqueue_membership_reminders(db)
    report.payment_reminders = await enqueue_payment_reminders(db)
    delivery = await deliver_pending(db)
    report.delivered = delivery.sent
    report.failed = delivery.failed
    return report
