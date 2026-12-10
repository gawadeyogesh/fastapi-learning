"""
Run (from the lesson_06_async folder):
    alembic upgrade head
    fastapi dev app/main.py
Then in /docs: POST /auth/register, then click "Authorize" (top right) and log in.
"""
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.api.router import api_router
from app.api.routes import demo
from app.core.config import get_settings
from app.db.session import engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    LIFESPAN = code that runs ONCE at startup (before `yield`)
    and ONCE at shutdown (after `yield`).
    Use it for shared, expensive resources: HTTP clients, DB pools, ML models, caches.
    (Replaces the old, deprecated @app.on_event("startup"/"shutdown").)
    """
    settings = get_settings()
    logger.info("Starting %s v%s (%s)", settings.app_name, settings.app_version, settings.environment)
    # ONE client for the whole app -> reuses TCP/TLS connections (much faster
    # than creating a new client per request).
    app.state.http_client = httpx.AsyncClient(timeout=settings.http_timeout_seconds)

    yield   # ---------------- the app serves requests here ----------------

    logger.info("Shutting down: closing HTTP client and DB pool")
    await app.state.http_client.aclose()
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None if settings.environment == "production" else "/redoc",
    )
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    if settings.environment != "production":
        app.include_router(demo.router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
