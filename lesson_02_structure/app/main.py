"""
Application entry point.

Run (from the lesson_02_structure folder):
    fastapi dev app/main.py
Docs:
    http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    """
    App FACTORY pattern: building the app inside a function lets tests
    (and different environments) create fresh, differently-configured apps.
    """
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        # Hide the docs in production (optional, common practice)
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None if settings.environment == "production" else "/redoc",
    )

    # All endpoints live under /api/v1/...  -> later you can add /api/v2
    # without breaking existing clients (API VERSIONING).
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
