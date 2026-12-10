"""
Central configuration.
"""
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Items API"
    app_version: str = "0.7.0"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # CHANGED in Lesson 6: async driver in the URL.
    #   SQLite:      sqlite+aiosqlite:///./app.db
    #   PostgreSQL:  postgresql+asyncpg://user:pass@localhost:5432/items
    database_url: str = "sqlite+aiosqlite:///./app.db"
    db_echo: bool = False

    default_page_size: int = 10
    max_page_size: int = 100

    jwt_secret_key: SecretStr = SecretStr("dev-only-change-me-in-env-file-0123456789abcdef")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # NEW in Lesson 6: external HTTP API
    exchange_api_url: str = "https://api.frankfurter.dev/v1"
    http_timeout_seconds: float = 5.0   # ALWAYS set a timeout on outgoing calls
    base_currency: str = "USD"          # item prices are stored in this currency

    # NEW in Lesson 7: logging + CORS
    log_level: str = "INFO"
    log_json: bool = False              # true in production -> one JSON object per log line
    # Browser apps (React/Vue...) on these origins may call the API.
    # In .env:  CORS_ORIGINS=["https://myapp.com","http://localhost:3000"]
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
