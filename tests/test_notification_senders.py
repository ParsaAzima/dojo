import json

import httpx
import pytest

from app.core.config import settings
from app.models.enums import NotificationChannel
from app.notifications.base import (
    NotificationConfigError,
    NotificationError,
    OutgoingMessage,
)
from app.notifications.email import ConsoleEmailSender, SmtpEmailSender
from app.notifications.registry import build_email_sender, build_sms_sender
from app.notifications.sms import (
    ConsoleSmsSender,
    KavenegarSmsSender,
    WebhookSmsSender,
)


def _sms(body: str = "hello") -> OutgoingMessage:
    return OutgoingMessage(
        channel=NotificationChannel.SMS, recipient="09120000000", body=body
    )


def _email() -> OutgoingMessage:
    return OutgoingMessage(
        channel=NotificationChannel.EMAIL,
        recipient="member@example.com",
        subject="Subject",
        body="Body text",
    )


async def test_console_senders_return_a_provider_id() -> None:
    sms = await ConsoleSmsSender().send(_sms())
    email = await ConsoleEmailSender().send(_email())
    assert sms.provider_message_id.startswith("console-")
    assert email.provider_message_id.startswith("console-")


async def test_webhook_sms_posts_json_and_reads_the_id() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json={"id": "abc-123"})

    sender = WebhookSmsSender(
        "https://sms.example.test/send",
        api_key="secret",
        sender="DOJO",
        transport=httpx.MockTransport(handler),
    )
    result = await sender.send(_sms("class reminder"))

    assert result.provider_message_id == "abc-123"
    assert captured["method"] == "POST"
    assert captured["auth"] == "Bearer secret"
    assert captured["payload"] == {
        "to": "09120000000",
        "text": "class reminder",
        "sender": "DOJO",
    }


async def test_webhook_sms_wraps_provider_errors() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(502))
    sender = WebhookSmsSender("https://sms.example.test/send", transport=transport)

    with pytest.raises(NotificationError, match="SMS gateway error"):
        await sender.send(_sms())


async def test_webhook_sms_requires_a_url() -> None:
    with pytest.raises(NotificationConfigError):
        WebhookSmsSender("")


async def test_kavenegar_sends_and_parses_the_message_id() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["params"] = dict(request.url.params)
        return httpx.Response(
            200,
            json={
                "return": {"status": 200, "message": "ok"},
                "entries": [{"messageid": 987654}],
            },
        )

    sender = KavenegarSmsSender(
        "test-key", sender="1000", transport=httpx.MockTransport(handler)
    )
    result = await sender.send(_sms("سلام"))

    assert result.provider_message_id == "987654"
    assert "test-key/sms/send.json" in captured["url"]
    assert captured["params"]["receptor"] == "09120000000"
    assert captured["params"]["message"] == "سلام"
    assert captured["params"]["sender"] == "1000"


async def test_kavenegar_rejects_non_success_status() -> None:
    transport = httpx.MockTransport(
        lambda _: httpx.Response(
            200, json={"return": {"status": 422, "message": "invalid receptor"}}
        )
    )
    sender = KavenegarSmsSender("key", transport=transport)

    with pytest.raises(NotificationError, match="invalid receptor"):
        await sender.send(_sms())


async def test_smtp_sender_builds_and_sends_a_message(monkeypatch) -> None:
    sent: dict = {}

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            sent["host"] = host
            sent["port"] = port

        def __enter__(self) -> "FakeSMTP":
            return self

        def __exit__(self, *args) -> None:
            return None

        def starttls(self) -> None:
            sent["starttls"] = True

        def login(self, username: str, password: str) -> None:
            sent["login"] = (username, password)

        def send_message(self, message) -> None:
            sent["subject"] = message["Subject"]
            sent["to"] = message["To"]
            sent["body"] = message.get_content()

    monkeypatch.setattr("app.notifications.email.smtplib.SMTP", FakeSMTP)
    sender = SmtpEmailSender(
        host="smtp.example.test",
        port=587,
        from_address="club@example.test",
        username="user",
        password="pass",
        starttls=True,
    )
    await sender.send(_email())

    assert sent["host"] == "smtp.example.test"
    assert sent["port"] == 587
    assert sent["starttls"] is True
    assert sent["login"] == ("user", "pass")
    assert sent["subject"] == "Subject"
    assert sent["to"] == "member@example.com"
    assert "Body text" in sent["body"]


def test_build_sms_sender_selects_the_configured_provider(monkeypatch) -> None:
    monkeypatch.setattr(settings, "sms_provider", "webhook")
    monkeypatch.setattr(settings, "sms_api_url", "https://sms.example.test/send")
    assert isinstance(build_sms_sender(), WebhookSmsSender)

    monkeypatch.setattr(settings, "sms_provider", "kavenegar")
    monkeypatch.setattr(settings, "sms_api_key", "key")
    assert isinstance(build_sms_sender(), KavenegarSmsSender)

    monkeypatch.setattr(settings, "sms_provider", "console")
    assert isinstance(build_sms_sender(), ConsoleSmsSender)


def test_build_sms_sender_rejects_unknown_providers(monkeypatch) -> None:
    monkeypatch.setattr(settings, "sms_provider", "carrier-pigeon")
    with pytest.raises(NotificationConfigError, match="Unknown SMS provider"):
        build_sms_sender()


def test_build_email_sender_selects_the_backend(monkeypatch) -> None:
    monkeypatch.setattr(settings, "email_backend", "smtp")
    assert isinstance(build_email_sender(), SmtpEmailSender)

    monkeypatch.setattr(settings, "email_backend", "console")
    assert isinstance(build_email_sender(), ConsoleEmailSender)


def test_build_email_sender_rejects_unknown_backends(monkeypatch) -> None:
    monkeypatch.setattr(settings, "email_backend", "fax")
    with pytest.raises(NotificationConfigError, match="Unknown email backend"):
        build_email_sender()
