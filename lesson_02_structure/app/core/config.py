"""
Central configuration.

PRODUCTION RULE: never hard-code settings (DB URLs, secrets, debug flags).
Read them from environment variables / a .env file, so the SAME code runs
in dev, staging and production with different config.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Each field can be overridden by an env var with the same name
    # (case-insensitive), e.g.  APP_NAME="My API"  or  DEBUG=true
    app_name: str = "Items API"
    app_version: str = "0.2.0"
    environment: str = "development"   # development | staging | production
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    model_config = SettingsConfigDict(
        env_file=".env",            # load values from .env if it exists
        env_file_encoding="utf-8",
        extra="ignore",             # ignore unknown vars in .env
    )


@lru_cache  # read env/.env only ONCE, then reuse the same object
def get_settings() -> Settings:
    return Settings()
