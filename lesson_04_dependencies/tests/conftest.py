"""
Shared fixtures. New in Lesson 4: we also override get_settings,
so tests control config (API key, page sizes) and never read your .env.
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

TEST_API_KEY = "test-key"


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        api_key=TEST_API_KEY,
        default_page_size=5,
        max_page_size=20,
        _env_file=None,          # ignore .env during tests
    )


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"X-API-Key": TEST_API_KEY}
