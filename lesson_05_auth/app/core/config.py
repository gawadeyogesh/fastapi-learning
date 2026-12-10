"""
Central configuration.
"""
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Items API"
    app_version: str = "0.5.0"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./app.db"
    db_echo: bool = False

    default_page_size: int = 10
    max_page_size: int = 100

    # NEW in Lesson 5 - JWT settings.
    # The secret signs every token: anyone who knows it can create tokens
    # for ANY user. Long, random, different per environment, never committed.
    #   python -c "import secrets; print(secrets.token_urlsafe(64))"
    jwt_secret_key: SecretStr = SecretStr("dev-only-change-me-in-env-file-0123456789abcdef")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
