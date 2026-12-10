"""
Central configuration.
"""
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Items API"
    app_version: str = "0.4.0"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./app.db"
    db_echo: bool = False

    # NEW in Lesson 4
    default_page_size: int = 10
    max_page_size: int = 100
    # Simple API key protecting WRITE endpoints (real user auth = Lesson 5).
    # SecretStr hides the value in logs/repr: print(settings) -> api_key=SecretStr('**********')
    api_key: SecretStr = SecretStr("dev-secret-key")

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
