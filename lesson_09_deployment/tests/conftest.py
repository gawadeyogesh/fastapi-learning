"""
Shared test setup (Lesson 8).

Test layers (folder = marker, added automatically below):
    tests/unit/         pure Python, no DB, no HTTP          -> pytest -m unit
    tests/integration/  services + a real database            -> pytest -m integration
    tests/api/          full HTTP requests through the app    -> pytest -m api

Database:
    default:  in-memory SQLite (fast, zero setup)
    real DB:  TEST_DATABASE_URL=postgresql+asyncpg://test:test@localhost:5433/test
              (start it with: docker compose -f docker-compose.test.yml up -d --wait)

Speed tricks used here:
    * tables are created ONCE per test session, not per test
    * every test runs inside a transaction that is ROLLED BACK at the end
      -> each test sees an empty DB, without re-creating tables
    * password hashing uses cheap Argon2 settings in tests
"""
import os

# Tests must not depend on the developer's .env (see Lesson 7: DEBUG=true would
# return stack traces instead of our JSON 500). Env vars beat .env values.
os.environ["DEBUG"] = "false"

import httpx  # noqa: E402
import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from pwdlib import PasswordHash  # noqa: E402
from pwdlib.hashers.argon2 import Argon2Hasher  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import models  # noqa: E402,F401
from app.api.deps import get_http_client  # noqa: E402
from app.core import security  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import enable_sqlite_foreign_keys, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.email_service import get_email_sender  # noqa: E402

API = "/api/v1"
PASSWORD = "Str0ngPassw0rd!"
FAKE_RATES = {"EUR": 0.9, "INR": 83.0, "GBP": 0.8}
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or "sqlite+aiosqlite://"   # empty -> SQLite
IS_SQLITE = TEST_DATABASE_URL.startswith("sqlite")


# ---------------------------------------------------------------------------
# Markers: every test runs on AnyIO; folder name -> unit / integration / api
# ---------------------------------------------------------------------------
@pytest.hookimpl(tryfirst=True)
def pytest_pycollect_makeitem(collector, name, obj):
    """
    Add the `anyio` marker to every test function.
    tryfirst=True: our hook must run BEFORE AnyIO's own pytest_pycollect_makeitem,
    which looks for this marker. Too late (or in pytest_collection_modifyitems)
    and @pytest.mark.parametrize breaks: "SubRequest object has no attribute param".
    """
    if collector.funcnamefilter(name) and callable(obj):
        pytest.mark.anyio(obj)


def pytest_collection_modifyitems(items):
    for item in items:
        for layer in ("unit", "integration", "api"):
            if f"tests{os.sep}{layer}{os.sep}" in str(item.path):
                item.add_marker(getattr(pytest.mark, layer))


def pytest_report_header(config):
    return f"test database: {'in-memory SQLite' if IS_SQLITE else TEST_DATABASE_URL}"


@pytest.fixture(scope="session")
def anyio_backend():
    # session scope -> session-scoped ASYNC fixtures (the engine) are allowed
    return "asyncio"


# ---------------------------------------------------------------------------
# Fast password hashing in tests
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session", autouse=True)
def fast_password_hashing():
    """
    Production Argon2 is slow ON PURPOSE (~50-100 ms per hash). Tests create
    many users, so we use the cheapest settings. Still REAL Argon2 - the code
    paths are identical, only the cost parameters differ.
    """
    original = security.password_hash
    security.password_hash = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=8, parallelism=1),))
    yield
    security.password_hash = original


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        jwt_secret_key="test-secret-key-that-is-long-enough-for-hs256-0123456789",
        access_token_expire_minutes=5,
        default_page_size=5,
        max_page_size=20,
        exchange_api_url="https://rates.test",
        _env_file=None,
    )


# ---------------------------------------------------------------------------
# Database: create tables ONCE, roll back after EVERY test
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
async def db_engine():
    if IS_SQLITE:
        engine = create_async_engine(TEST_DATABASE_URL, poolclass=StaticPool)

        # SQLite's Python driver handles transactions in a way that breaks
        # SAVEPOINTs. This official SQLAlchemy recipe lets SQLAlchemy control
        # BEGIN itself, so the rollback-per-test trick works on SQLite too.
        @event.listens_for(engine.sync_engine, "connect")
        def _no_driver_transactions(dbapi_connection, _record):
            dbapi_connection.isolation_level = None

        @event.listens_for(engine.sync_engine, "begin")
        def _emit_begin(conn):
            conn.exec_driver_sql("BEGIN")

        enable_sqlite_foreign_keys(engine)   # same rule as the app (see app/db/session.py)
    else:
        engine = create_async_engine(TEST_DATABASE_URL)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)    # start clean (real DB may have leftovers)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine):
    """
    One OUTER transaction per test. The app's `await db.commit()` only commits
    a SAVEPOINT inside it (join_transaction_mode="create_savepoint"), so at the
    end we roll back EVERYTHING the test wrote. Next test: empty tables again.
    """
    async with db_engine.connect() as connection:
        outer = await connection.begin()
        session = AsyncSession(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
            autoflush=False,
        )
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()


# ---------------------------------------------------------------------------
# Fakes for external things
# ---------------------------------------------------------------------------
class FakeEmailSender:
    def __init__(self) -> None:
        self.outbox: list[dict] = []

    async def send(self, to: str, subject: str, body: str) -> None:
        self.outbox.append({"to": to, "subject": subject, "body": body})


@pytest.fixture
def fake_email() -> FakeEmailSender:
    return FakeEmailSender()


@pytest.fixture
def rates_handler():
    """Answers fake exchange-rate calls. Set `.behaviour` to "error" / "timeout"."""
    class Handler:
        def __init__(self) -> None:
            self.behaviour = "ok"
            self.calls: list[httpx.Request] = []

        def __call__(self, request: httpx.Request) -> httpx.Response:
            self.calls.append(request)
            if self.behaviour == "timeout":
                raise httpx.ReadTimeout("too slow", request=request)
            if self.behaviour == "error":
                return httpx.Response(500, json={"message": "boom"})
            target = request.url.params["to"]
            if target not in FAKE_RATES:
                return httpx.Response(404, json={"message": "not found"})
            return httpx.Response(200, json={"base": "USD", "rates": {target: FAKE_RATES[target]}})

    return Handler()


# ---------------------------------------------------------------------------
# HTTP client for API tests
# ---------------------------------------------------------------------------
@pytest.fixture
async def client(db_session, test_settings, fake_email, rates_handler):
    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(rates_handler))
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_email_sender] = lambda: fake_email
    app.dependency_overrides[get_http_client] = lambda: mock_http
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
    await mock_http.aclose()


# ---------------------------------------------------------------------------
# User helpers (API level)
# ---------------------------------------------------------------------------
async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    r = await client.post(f"{API}/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def make_user(client):
    async def _make(email: str) -> dict[str, str]:
        r = await client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
        assert r.status_code == 201, r.text
        return await login(client, email)
    return _make


@pytest.fixture
async def alice(make_user):
    return await make_user("alice@example.com")


@pytest.fixture
async def bob(make_user):
    return await make_user("bob@example.com")


@pytest.fixture
async def admin(client, db_session):
    from tests.factories import create_user
    await create_user(db_session, email="admin@example.com", is_superuser=True)
    return await login(client, "admin@example.com")
