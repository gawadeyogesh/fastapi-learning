"""
Run (from the lesson_07_errors_logging folder):
    alembic upgrade head
    fastapi dev app/main.py
Then in /docs: POST /auth/register, then click "Authorize" (top right) and log in.
"""
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.exception_handlers import register_exception_handlers, unhandled_exception_handler
from app.api.router import api_router
from app.api.routes import demo
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.middleware import REQUEST_ID_HEADER, RequestContextMiddleware
from app.db.session import engine

logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logger.info("Starting %s v%s (%s)", settings.app_name, settings.app_version, settings.environment)
    app.state.http_client = httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    yield
    logger.info("Shutting down: closing HTTP client and DB pool")
    await app.state.http_client.aclose()
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    # NEW in Lesson 7: configure logging FIRST, before anything logs
    setup_logging(settings.log_level, settings.log_json)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None if settings.environment == "production" else "/redoc",
    )

    # ---------------- NEW: middleware ----------------
    # Order: the LAST one added is the OUTERMOST (runs first on the way in).
    app.add_middleware(RequestContextMiddleware, on_unhandled_error=unhandled_exception_handler)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,           # exact list, never "*" in production
        allow_credentials=False,                       # we use Bearer tokens, not cookies
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],            # let browser JS read the request id
        max_age=600,                                   # browser caches preflight for 10 min
    )

    # ---------------- NEW: one error format for everything ----------------
    register_exception_handlers(app)

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    if settings.environment != "production":
        app.include_router(demo.router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
