"""Email adapters: console for development, SMTP for production."""

import asyncio
import logging
import smtplib
import uuid
from email.message import EmailMessage

from app.notifications.base import (
    NotificationError,
    OutgoingMessage,
    SendResult,
)

logger = logging.getLogger(__name__)


class ConsoleEmailSender:
    """Log messages instead of sending them (development)."""

    async def send(self, message: OutgoingMessage) -> SendResult:
        logger.info(
            "EMAIL to %s | subject=%s | %s",
            message.recipient,
            message.subject,
            message.body,
        )
        return SendResult(provider_message_id=f"console-{uuid.uuid4().hex[:12]}")


class SmtpEmailSender:
    """Blocking ``smtplib`` wrapped in a worker thread."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        from_address: str,
        username: str | None = None,
        password: str | None = None,
        starttls: bool = True,
        timeout: float = 10.0,
    ) -> None:
        self.host = host
        self.port = port
        self.from_address = from_address
        self.username = username
        self.password = password
        self.starttls = starttls
        self.timeout = timeout

    async def send(self, message: OutgoingMessage) -> SendResult:
        return await asyncio.to_thread(self._send_sync, message)

    def _send_sync(self, message: OutgoingMessage) -> SendResult:
        email = EmailMessage()
        email["From"] = self.from_address
        email["To"] = message.recipient
        email["Subject"] = message.subject or "(no subject)"
        email.set_content(message.body)

        try:
            with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as client:
                if self.starttls:
                    client.starttls()
                if self.username:
                    client.login(self.username, self.password or "")
                client.send_message(email)
        except (OSError, smtplib.SMTPException) as exc:
            raise NotificationError(f"SMTP error: {exc}") from exc
        return SendResult()
