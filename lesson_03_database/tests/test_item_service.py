import pytest

from app.schemas.item import ItemCreate, ItemUpdate
from app.services.item_service import ItemNotFoundError, ItemService


def test_create_and_update(db_session):
    svc = ItemService(db_session)
    item = svc.create(ItemCreate(name="Pen", price=10))
    assert item.id == 1
    updated = svc.update(item.id, ItemUpdate(price=12))
    assert float(updated.price) == 12 and updated.name == "Pen"


def test_get_missing_raises(db_session):
    with pytest.raises(ItemNotFoundError):
        ItemService(db_session).get(99)
