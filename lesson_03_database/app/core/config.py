"""
Central configuration (from Lesson 2) + DATABASE_URL.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Items API"
    app_version: str = "0.3.0"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # NEW: database connection string.
    #   SQLite (file, zero setup):  sqlite:///./app.db
    #   PostgreSQL (production):    postgresql+psycopg://user:pass@localhost:5432/items
    database_url: str = "sqlite:///./app.db"
    db_echo: bool = False  # True -> print every SQL query (great for learning)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
