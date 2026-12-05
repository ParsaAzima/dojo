from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import NotificationChannel, NotificationStatus


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    member_id: int | None
    channel: NotificationChannel
    recipient: str
    subject: str | None
    body: str
    template: str
    status: NotificationStatus
    attempts: int
    last_error: str | None
    scheduled_at: datetime
    sent_at: datetime | None
    provider_message_id: str | None
    created_at: datetime


class MemberNotificationRead(BaseModel):
    """Member-facing view without provider internals."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    channel: NotificationChannel
    recipient: str
    subject: str | None
    body: str
    template: str
    status: NotificationStatus
    scheduled_at: datetime
    sent_at: datetime | None
    created_at: datetime


class NotificationRunReport(BaseModel):
    membership_reminders: int
    payment_reminders: int
    delivered: int
    failed: int
