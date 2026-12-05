"""Notification providers (SMS first, email as a fallback)."""

from app.notifications.base import (
    NotificationConfigError,
    NotificationError,
    NotificationSender,
    OutgoingMessage,
    SendResult,
)
from app.notifications.registry import build_sender, get_sender, reset_senders

__all__ = [
    "NotificationConfigError",
    "NotificationError",
    "NotificationSender",
    "OutgoingMessage",
    "SendResult",
    "build_sender",
    "get_sender",
    "reset_senders",
]
