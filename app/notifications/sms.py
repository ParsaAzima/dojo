"""SMS provider adapters.

``console`` is the development default and only logs. ``kavenegar`` speaks the
Kavenegar REST API; ``webhook`` posts a generic JSON body to any HTTP gateway.
"""

import logging
import uuid

import httpx

from app.notifications.base import (
    NotificationConfigError,
    NotificationError,
    OutgoingMessage,
    SendResult,
)

logger = logging.getLogger(__name__)


class ConsoleSmsSender:
    """Log messages instead of sending them (development)."""

    async def send(self, message: OutgoingMessage) -> SendResult:
        logger.info("SMS to %s: %s", message.recipient, message.body)
        return SendResult(provider_message_id=f"console-{uuid.uuid4().hex[:12]}")


class WebhookSmsSender:
    """Provider-agnostic HTTP adapter.

    Posts ``{"to", "text", "sender"?}`` as JSON and optionally sends
    ``Authorization: Bearer <api_key>``. Any 2xx response is treated as success.
    """

    def __init__(
        self,
        url: str,
        *,
        api_key: str | None = None,
        sender: str | None = None,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not url:
            raise NotificationConfigError("DOJO_SMS_API_URL is required for webhook SMS")
        self.url = url
        self.api_key = api_key
        self.sender = sender
        self.timeout = timeout
        self.transport = transport

    async def send(self, message: OutgoingMessage) -> SendResult:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload: dict[str, str] = {"to": message.recipient, "text": message.body}
        if self.sender:
            payload["sender"] = self.sender

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout, transport=self.transport
            ) as client:
                response = await client.post(self.url, json=payload, headers=headers)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise NotificationError(f"SMS gateway error: {exc}") from exc

        message_id = None
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict):
            raw_id = data.get("message_id") or data.get("id") or data.get("messageId")
            message_id = str(raw_id) if raw_id else None
        return SendResult(provider_message_id=message_id)


class KavenegarSmsSender:
    """Adapter for the popular Iranian Kavenegar SMS API."""

    def __init__(
        self,
        api_key: str,
        *,
        sender: str | None = None,
        timeout: float = 10.0,
        base_url: str = "https://api.kavenegar.com/v1",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise NotificationConfigError("DOJO_SMS_API_KEY is required for Kavenegar")
        self.api_key = api_key
        self.sender = sender
        self.timeout = timeout
        self.base_url = base_url.rstrip("/")
        self.transport = transport

    async def send(self, message: OutgoingMessage) -> SendResult:
        params = {"receptor": message.recipient, "message": message.body}
        if self.sender:
            params["sender"] = self.sender

        url = f"{self.base_url}/{self.api_key}/sms/send.json"
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout, transport=self.transport
            ) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise NotificationError(f"Kavenegar error: {exc}") from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise NotificationError("Kavenegar returned a non-JSON response") from exc

        status = (data.get("return") or {}).get("status")
        if status not in (200, "200"):
            message = (data.get("return") or {}).get("message") or "unknown error"
            raise NotificationError(f"Kavenegar rejected the message: {message}")

        entries = data.get("entries") or []
        message_id = None
        if entries and isinstance(entries[0], dict):
            raw_id = entries[0].get("messageid")
            message_id = str(raw_id) if raw_id is not None else None
        return SendResult(provider_message_id=message_id)
