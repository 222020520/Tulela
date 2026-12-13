"""Typed application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TULELA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    app_name: str = "TULELA"
    environment: str = "development"
    host: str = "127.0.0.1"
    port: int = 8765
    tls_certfile: str = ""
    tls_keyfile: str = ""
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"
    memory_db_path: str = ".tulela/memory.sqlite3"
    audit_db_path: str = ".tulela/audit.sqlite3"
    approval_db_path: str = ".tulela/approvals.sqlite3"
    user_db_path: str = ".tulela/users.sqlite3"
    session_db_path: str = ".tulela/sessions.sqlite3"
    device_db_path: str = ".tulela/devices.sqlite3"
    session_ttl_seconds: int = 43_200
    approval_key: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings so every module uses one configuration."""
    return Settings()
