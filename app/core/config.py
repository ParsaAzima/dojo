from functools import lru_cache

from pydantic import model_validator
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

    # Rate limiting (per client IP, per minute)
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 10
    rate_limit_writes_per_minute: int = 60

    # Database
    database_url: str = "sqlite+aiosqlite:///./dojo.db"
    sql_echo: bool = False
    auto_create_tables: bool = True

    # CORS
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @model_validator(mode="after")
    def enforce_production_safety(self) -> "Settings":
        """Fail fast instead of silently shipping an insecure deployment."""
        if self.is_production:
            if self.secret_key == DEFAULT_SECRET_KEY:
                raise ValueError(
                    "DOJO_SECRET_KEY must be changed before running in production"
                )
            if len(self.secret_key.encode("utf-8")) < 32:
                raise ValueError(
                    "DOJO_SECRET_KEY must be at least 32 bytes long in production"
                )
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
