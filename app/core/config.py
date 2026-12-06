from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "dev-insecure-secret-key-change-me-in-production"


class Settings(BaseSettings):
    """Application settings, loaded from environment variables prefixed with ``DOJO_``."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="DOJO_",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    env: str = "development"
    club_name: str = "Dojo"
    club_timezone: str = "UTC"
    # Display settings for the management UI: ISO 4217 currency code and the
    # formatting locale ("fa" renders Persian digits and the Jalali calendar).
    club_currency: str = "USD"
    club_locale: str = "en"
    api_v1_prefix: str = "/api/v1"

    # Security
    secret_key: str = DEFAULT_SECRET_KEY
    jwt_key_id: str = "default"
    jwt_previous_keys: dict[str, str] = {}
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    login_max_attempts: int = 5
    login_window_minutes: int = 15
    login_lockout_minutes: int = 15
    invite_expire_hours: int = 72
    reset_expire_hours: int = 2
    checkin_token_ttl_seconds: int = 120

    # Rate limiting (per client IP, per minute)
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 10
    rate_limit_writes_per_minute: int = 60

    # Notifications
    notifications_enabled: bool = True
    notification_channel_priority: list[str] = ["sms", "email"]
    reminder_days_before_expiry: list[int] = [7, 3, 1]
    payment_reminder_after_days: int = 3
    welcome_message_enabled: bool = True
    notification_max_attempts: int = 3
    notification_retry_minutes: int = 5
    notification_dispatch_batch_size: int = 50
    notification_poll_seconds: int = 60

    # SMS (provider-agnostic; "console" logs messages instead of sending)
    sms_provider: str = "console"  # console | kavenegar | webhook
    sms_api_url: str | None = None
    sms_api_key: str | None = None
    sms_sender: str | None = None
    sms_timeout_seconds: float = 10.0

    # Email (console for development, SMTP for production)
    email_backend: str = "console"  # console | smtp
    email_from: str = "no-reply@dojo.local"
    smtp_host: str = "localhost"
    smtp_port: int = 25
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    smtp_timeout_seconds: float = 10.0

    # Logging & observability
    log_level: str = "INFO"
    log_json: bool = True
    slow_request_ms: int = 1000
    sentry_dsn: str | None = None
    sentry_traces_sample_rate: float = 0.1

    # Media storage (local filesystem by default, S3-compatible bucket in production)
    storage_backend: str = "local"  # local | s3
    storage_local_dir: str = "media"
    storage_public_base_url: str = "/media"
    photo_max_bytes: int = 2_000_000
    s3_endpoint_url: str | None = None
    s3_bucket: str | None = None
    s3_region: str = "us-east-1"
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_public_base_url: str | None = None

    # Pagination guardrail (endpoints may allow less, never more)
    max_page_size: int = 200

    # Database
    database_url: str = "sqlite+aiosqlite:///./dojo.db"
    sql_echo: bool = False
    auto_create_tables: bool = True

    # Connection pool (PostgreSQL only; SQLite uses its own pool)
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle_seconds: int = 1800

    # CORS
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("club_timezone")
    @classmethod
    def valid_club_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown club_timezone {value!r}") from exc
        return value

    @field_validator("club_currency")
    @classmethod
    def valid_club_currency(cls, value: str) -> str:
        code = value.strip().upper()
        if len(code) != 3 or not code.isalpha():
            raise ValueError(f"club_currency must be a 3-letter ISO 4217 code, got {value!r}")
        return code

    @field_validator("club_locale")
    @classmethod
    def valid_club_locale(cls, value: str) -> str:
        locale = value.strip().lower()
        if locale not in {"en", "fa"}:
            raise ValueError(f"club_locale must be 'en' or 'fa', got {value!r}")
        return locale

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @model_validator(mode="after")
    def enforce_production_safety(self) -> "Settings":
        """Fail fast instead of silently shipping an insecure deployment."""
        if self.is_production:
            if self.secret_key == DEFAULT_SECRET_KEY:
                raise ValueError("DOJO_SECRET_KEY must be changed before running in production")
            if len(self.secret_key.encode("utf-8")) < 32:
                raise ValueError("DOJO_SECRET_KEY must be at least 32 bytes long in production")
            if self.auto_create_tables:
                raise ValueError(
                    "DOJO_AUTO_CREATE_TABLES must be false in production; "
                    "manage the schema with Alembic"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
