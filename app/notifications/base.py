from dataclasses import dataclass
from typing import Protocol

from app.models.enums import NotificationChannel


class NotificationError(Exception):
    """A provider rejected the message or could not be reached."""


class NotificationConfigError(NotificationError):
    """The configured provider is missing required settings."""


@dataclass(frozen=True, slots=True)
class OutgoingMessage:
    channel: NotificationChannel
    recipient: str
    body: str
    subject: str | None = None


@dataclass(frozen=True, slots=True)
class SendResult:
    provider_message_id: str | None = None


class NotificationSender(Protocol):
    """Minimal async interface every provider adapter implements."""

    async def send(self, message: OutgoingMessage) -> SendResult: ...
