"""
Run (from the lesson_03_database folder):
    alembic upgrade head        # create/upgrade the database tables FIRST
Then in /docs: POST /auth/register, then click "Authorize" (top right) and log in.
    fastapi dev app/main.py
"""
from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None if settings.environment == "production" else "/redoc",
    )
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    # NOTE: we do NOT call Base.metadata.create_all() here.
    # In production, tables are created/changed ONLY by Alembic migrations.
    return app


app = create_app()
