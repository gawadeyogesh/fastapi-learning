"""
ASYNC engine + session.

Lesson 3 (sync)                      Lesson 6 (async)
---------------------------------    -------------------------------------
create_engine(...)                   create_async_engine(...)
sessionmaker(...)                    async_sessionmaker(...)
Session                              AsyncSession
db.commit()                          await db.commit()
"""
from collections.abc import AsyncIterator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    echo=settings.db_echo,
    pool_pre_ping=True,
)


def enable_sqlite_foreign_keys(async_engine) -> None:
    """
    SQLite does NOT check foreign keys unless asked, per connection.
    Without this, items.owner_id=999 (no such user) is silently accepted and
    ondelete="SET NULL" does nothing. PostgreSQL always enforces them.
    (Found by a test in Lesson 8.)
    """
    @event.listens_for(async_engine.sync_engine, "connect")
    def _fk_on(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


if settings.database_url.startswith("sqlite"):
    enable_sqlite_foreign_keys(engine)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    autoflush=False,
    # IMPORTANT for async: after commit, don't "expire" objects. Otherwise reading
    # item.name later would trigger a hidden DB query = an error in async code.
    expire_on_commit=False,
)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:   # closed automatically at the end
        yield session
