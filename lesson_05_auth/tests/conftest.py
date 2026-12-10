"""
Shared fixtures. New in Lesson 5: helpers to register users and get tokens.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (registers all models; NOT "import app.models")
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.schemas.user import UserCreate
from app.services.user_service import UserService

API = "/api/v1"
PASSWORD = "Str0ngPassw0rd!"


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        jwt_secret_key="test-secret-key-that-is-long-enough-for-hs256-0123456789",
        access_token_expire_minutes=5,
        default_page_size=5,
        max_page_size=20,
        _env_file=None,
    )


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def client(db_session, test_settings):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login(client, email: str, password: str = PASSWORD) -> dict[str, str]:
    """Log in and return the Authorization header."""
    r = client.post(f"{API}/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def make_user(client):
    """Factory: make_user("a@x.com") -> registers via the API and returns auth headers."""
    def _make(email: str) -> dict[str, str]:
        r = client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
        assert r.status_code == 201, r.text
        return login(client, email)
    return _make


@pytest.fixture
def alice(make_user):
    return make_user("alice@example.com")


@pytest.fixture
def bob(make_user):
    return make_user("bob@example.com")


@pytest.fixture
def admin(client, db_session):
    # Superusers can't be created via the API -> create directly with the service
    UserService(db_session).create(UserCreate(email="admin@example.com", password=PASSWORD), is_superuser=True)
    return login(client, "admin@example.com")
