from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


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
    secret_key: str = "dev-insecure-secret-key-change-me-in-production"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14

    # Database
    database_url: str = "sqlite+aiosqlite:///./dojo.db"
    sql_echo: bool = False
    auto_create_tables: bool = True

    # CORS
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
