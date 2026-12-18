"""
Central configuration.

NEW in Lesson 9: FAIL FAST in production.
If ENVIRONMENT=production and the config is unsafe (default JWT secret,
DEBUG on, SQLite, "*" in CORS...), the app REFUSES TO START with a clear
error - instead of running insecurely and nobody noticing.
"""
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-change-me-in-env-file-0123456789abcdef"


class Settings(BaseSettings):
    app_name: str = "Items API"
    app_version: str = "0.9.0"
    # Literal: a typo like ENVIRONMENT=prodution is an error at startup
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    #   SQLite:      sqlite+aiosqlite:///./app.db
    #   PostgreSQL:  postgresql+asyncpg://user:pass@localhost:5432/items
    database_url: str = "sqlite+aiosqlite:///./app.db"
    db_echo: bool = False
    # NEW in Lesson 9: connection pool per worker process (PostgreSQL)
    db_pool_size: int = 5
    db_max_overflow: int = 10

    default_page_size: int = 10
    max_page_size: int = 100

    jwt_secret_key: SecretStr = SecretStr(DEV_JWT_SECRET)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    exchange_api_url: str = "https://api.frankfurter.dev/v1"
    http_timeout_seconds: float = 5.0
    base_currency: str = "USD"

    log_level: str = "INFO"
    log_json: bool = False
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def check_production_safety(self) -> "Settings":
        if not self.is_production:
            return self
        problems = []
        secret = self.jwt_secret_key.get_secret_value()
        if secret == DEV_JWT_SECRET or len(secret) < 32:
            problems.append("JWT_SECRET_KEY must be set to a random value of 32+ characters")
        if self.debug:
            problems.append("DEBUG must be false (debug shows stack traces to clients)")
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL must not be SQLite (use PostgreSQL)")
        if "*" in self.cors_origins:
            problems.append('CORS_ORIGINS must list exact origins, not "*"')
        if problems:
            raise ValueError("Unsafe production configuration:\n  - " + "\n  - ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
