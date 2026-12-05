from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import NotificationChannel, NotificationStatus, enum_type


class Notification(TimestampMixin, Base):
    """A message waiting in the outbox to be delivered by a worker.

    Request handlers only ever insert rows here; delivery happens outside the
    request lifecycle so a slow SMS/email provider never blocks a response.
    """

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int | None] = mapped_column(
        ForeignKey("members.id", ondelete="SET NULL"), index=True, nullable=True
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        enum_type(NotificationChannel, length=20), nullable=False, index=True
    )
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(200), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    template: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    status: Mapped[NotificationStatus] = mapped_column(
        enum_type(NotificationStatus, length=20),
        default=NotificationStatus.PENDING,
        nullable=False,
        index=True,
    )
    attempts: Mapped[int] = mapped_column(default=0, server_default="0", nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, index=True
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(
        String(120), nullable=True
    )
    # Unique when set, which makes reminder generation idempotent.
    dedupe_key: Mapped[str | None] = mapped_column(
        String(120), unique=True, nullable=True
    )
