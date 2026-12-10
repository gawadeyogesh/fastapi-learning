"""
conftest.py = shared pytest fixtures, auto-discovered by pytest.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.item_service import ItemService, get_item_service


@pytest.fixture
def client():
    # DEPENDENCY OVERRIDE: each test gets a brand-new, empty ItemService,
    # so tests never affect each other.
    fresh_service = ItemService()
    app.dependency_overrides[get_item_service] = lambda: fresh_service
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
