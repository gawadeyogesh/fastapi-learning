import pytest

from app.schemas.item import ItemCreate, ItemUpdate
from app.services.item_service import ItemNotFoundError, ItemService


def test_create_update_delete(db_session, owner):
    svc = ItemService(db_session)
    item = svc.create(ItemCreate(name="Pen", price=10), owner=owner)
    updated = svc.update(item, ItemUpdate(price=12))
    assert float(updated.price) == 12 and updated.name == "Pen"
    svc.delete(updated)
    with pytest.raises(ItemNotFoundError):
        svc.get(item.id)


def test_list_returns_total(db_session, owner):
    svc = ItemService(db_session)
    for i in range(3):
        svc.create(ItemCreate(name=f"n{i}", price=1), owner=owner)
    items, total = svc.list(limit=2)
    assert len(items) == 2 and total == 3


@pytest.fixture
def owner(db_session):
    from app.schemas.user import UserCreate
    from app.services.user_service import UserService
    return UserService(db_session).create(UserCreate(email="o@example.com", password="Str0ngPassw0rd!"))
