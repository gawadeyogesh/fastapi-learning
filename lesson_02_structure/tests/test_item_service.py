"""
UNIT tests for the service - no HTTP, no TestClient. Fast and simple.
This is possible only because business logic is separated from routes.
"""
import pytest

from app.schemas.item import ItemCreate, ItemUpdate
from app.services.item_service import ItemNotFoundError, ItemService


def test_create_and_update():
    svc = ItemService()
    item = svc.create(ItemCreate(name="Pen", price=10))
    assert item.id == 1
    updated = svc.update(item.id, ItemUpdate(price=12))
    assert updated.price == 12 and updated.name == "Pen"


def test_get_missing_raises():
    with pytest.raises(ItemNotFoundError):
        ItemService().get(99)
