"""
ASYNC test setup.

* Tests are `async def` and run on the event loop via the AnyIO pytest plugin
  (AnyIO is already installed with FastAPI - no extra package needed).
* httpx.AsyncClient + ASGITransport calls the app directly in memory (no server).
* The external exchange-rate API is replaced by httpx.MockTransport:
  tests NEVER call the real internet (fast, free, deterministic).
* The email sender is replaced by a fake that records emails in a list.
"""
import os

# Tests must not depend on the developer's .env. With DEBUG=true, Starlette
# returns the full stack trace for 500 errors instead of calling our handler.
# Environment variables beat .env values in pydantic-settings.
os.environ["DEBUG"] = "false"

import httpx  # noqa: E402
import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.api.deps import get_http_client
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.schemas.user import UserCreate
from app.services.email_service import get_email_sender
from app.services.user_service import UserService

API = "/api/v1"
PASSWORD = "Str0ngPassw0rd!"
FAKE_RATES = {"EUR": 0.9, "INR": 83.0, "GBP": 0.8}


def pytest_collection_modifyitems(items):
    """Mark every test to run with AnyIO (so we don't repeat @pytest.mark.anyio)."""
    for item in items:
        item.add_marker(pytest.mark.anyio)


@pytest.fixture
def anyio_backend():
    return "asyncio"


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


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)    # create_all is sync -> run_sync
    session = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)()
    try:
        yield session
    finally:
        await session.close()
        await engine.dispose()


# ---------------- fakes for external things ----------------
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
    """
    The function that answers fake HTTP calls. Tests can replace
    `rates_handler.behaviour` to simulate errors / timeouts.
    """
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


@pytest.fixture
async def client(db_session, test_settings, fake_email, rates_handler):
    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(rates_handler))
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_email_sender] = lambda: fake_email
    app.dependency_overrides[get_http_client] = lambda: mock_http
    # raise_app_exceptions=False: return the 500 response (like a real server)
    # instead of re-raising the bug inside the test
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
    await mock_http.aclose()


# ---------------- user helpers ----------------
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
    await UserService(db_session).create(
        UserCreate(email="admin@example.com", password=PASSWORD), is_superuser=True
    )
    return await login(client, "admin@example.com")
