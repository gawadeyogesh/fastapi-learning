"""
Engine + session factory + the get_db dependency.

ENGINE  = the connection pool to the database (create ONCE per app).
SESSION = one "unit of work" / conversation with the DB (create ONE PER REQUEST).
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

connect_args = {}
if settings.database_url.startswith("sqlite"):
    # SQLite only: allow use from FastAPI's worker threads
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.database_url,
    echo=settings.db_echo,
    pool_pre_ping=True,          # check connection is alive before using it
    connect_args=connect_args,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency: opens a session for the request and ALWAYS closes it,
    even if the endpoint raises an error (that's what `yield` + `finally` gives us).
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
