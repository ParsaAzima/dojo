"""Build and cache the sender for each notification channel."""

from app.core.config import Settings, settings
from app.models.enums import NotificationChannel
from app.notifications.base import NotificationConfigError, NotificationSender
from app.notifications.email import ConsoleEmailSender, SmtpEmailSender
from app.notifications.sms import (
    ConsoleSmsSender,
    KavenegarSmsSender,
    WebhookSmsSender,
)

_senders: dict[NotificationChannel, NotificationSender] = {}


def build_sms_sender(cfg: Settings = settings) -> NotificationSender:
    provider = (cfg.sms_provider or "console").strip().lower()
    if provider == "console":
        return ConsoleSmsSender()
    if provider == "kavenegar":
        return KavenegarSmsSender(
            cfg.sms_api_key or "",
            sender=cfg.sms_sender,
            timeout=cfg.sms_timeout_seconds,
        )
    if provider in {"webhook", "http"}:
        return WebhookSmsSender(
            cfg.sms_api_url or "",
            api_key=cfg.sms_api_key,
            sender=cfg.sms_sender,
            timeout=cfg.sms_timeout_seconds,
        )
    raise NotificationConfigError(f"Unknown SMS provider: {cfg.sms_provider}")


def build_email_sender(cfg: Settings = settings) -> NotificationSender:
    backend = (cfg.email_backend or "console").strip().lower()
    if backend == "console":
        return ConsoleEmailSender()
    if backend == "smtp":
        return SmtpEmailSender(
            host=cfg.smtp_host,
            port=cfg.smtp_port,
            from_address=cfg.email_from,
            username=cfg.smtp_username,
            password=cfg.smtp_password,
            starttls=cfg.smtp_starttls,
            timeout=cfg.smtp_timeout_seconds,
        )
    raise NotificationConfigError(f"Unknown email backend: {cfg.email_backend}")


def build_sender(
    channel: NotificationChannel, cfg: Settings = settings
) -> NotificationSender:
    if channel is NotificationChannel.SMS:
        return build_sms_sender(cfg)
    if channel is NotificationChannel.EMAIL:
        return build_email_sender(cfg)
    raise NotificationConfigError(f"Unsupported notification channel: {channel}")


def get_sender(channel: NotificationChannel) -> NotificationSender:
    """Return a cached sender so HTTP clients are not rebuilt per message."""
    sender = _senders.get(channel)
    if sender is None:
        sender = build_sender(channel)
        _senders[channel] = sender
    return sender


def reset_senders() -> None:
    """Clear the cache (used by tests after changing settings)."""
    _senders.clear()
