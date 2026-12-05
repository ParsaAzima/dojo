import sentry_sdk

from app.core.config import settings
from app.core.observability import init_sentry


def test_sentry_is_disabled_without_a_dsn(monkeypatch) -> None:
    monkeypatch.setattr(settings, "sentry_dsn", None)
    assert init_sentry() is False


def test_sentry_is_initialised_from_settings(monkeypatch) -> None:
    captured: dict = {}
    monkeypatch.setattr(settings, "sentry_dsn", "https://key@sentry.example/1")
    monkeypatch.setattr(settings, "sentry_traces_sample_rate", 0.25)
    monkeypatch.setattr(sentry_sdk, "init", lambda **kwargs: captured.update(kwargs))

    assert init_sentry() is True
    assert captured["dsn"] == "https://key@sentry.example/1"
    assert captured["traces_sample_rate"] == 0.25
    assert captured["send_default_pii"] is False
    assert captured["environment"] == settings.env
