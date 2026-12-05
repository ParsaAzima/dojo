import pytest
from pydantic import ValidationError

from app.core.config import DEFAULT_SECRET_KEY, Settings


def test_production_rejects_default_secret_key() -> None:
    with pytest.raises(ValidationError, match="DOJO_SECRET_KEY"):
        Settings(env="production", auto_create_tables=False)


def test_production_rejects_short_secret_key() -> None:
    with pytest.raises(ValidationError, match="at least 32 bytes"):
        Settings(
            env="production",
            secret_key="too-short-secret",
            auto_create_tables=False,
        )


def test_production_rejects_auto_create_tables() -> None:
    with pytest.raises(ValidationError, match="DOJO_AUTO_CREATE_TABLES"):
        Settings(
            env="production",
            secret_key="a-secure-production-secret-key-123",
            auto_create_tables=True,
        )


def test_production_accepts_hardened_settings() -> None:
    settings = Settings(
        env="production",
        secret_key="a-secure-production-secret-key-123",
        auto_create_tables=False,
    )
    assert settings.is_production
    assert settings.secret_key != DEFAULT_SECRET_KEY


def test_development_keeps_convenient_defaults() -> None:
    settings = Settings(env="development")
    assert not settings.is_production
    assert settings.secret_key == DEFAULT_SECRET_KEY
