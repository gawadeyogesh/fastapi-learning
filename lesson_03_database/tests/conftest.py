"""
Tests use a SEPARATE in-memory SQLite DB - never touch your real data.
Each test gets brand-new empty tables.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app import models  # noqa: F401  (registers all models; NOT "import app.models" - that would overwrite the `app` variable!)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",                               # in-memory
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,                      # share ONE connection -> same in-memory DB
    )
    Base.metadata.create_all(engine)               # OK for tests (not for prod)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def client(db_session):
    # Override get_db -> the whole chain (service, routes) now uses the test DB
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
