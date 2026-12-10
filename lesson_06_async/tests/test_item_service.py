import pytest

from app.schemas.item import ItemCreate, ItemUpdate
from app.schemas.user import UserCreate
from app.services.item_service import ItemNotFoundError, ItemService
from app.services.user_service import UserService


@pytest.fixture
async def owner(db_session):
    return await UserService(db_session).create(UserCreate(email="o@example.com", password="Str0ngPassw0rd!"))


async def test_create_update_delete(db_session, owner):
    svc = ItemService(db_session)
    item = await svc.create(ItemCreate(name="Pen", price=10), owner=owner)
    updated = await svc.update(item, ItemUpdate(price=12))
    assert float(updated.price) == 12 and updated.name == "Pen"
    await svc.delete(updated)
    with pytest.raises(ItemNotFoundError):
        await svc.get(item.id)


async def test_list_returns_total(db_session, owner):
    svc = ItemService(db_session)
    for i in range(3):
        await svc.create(ItemCreate(name=f"n{i}", price=1), owner=owner)
    items, total = await svc.list(limit=2)
    assert len(items) == 2 and total == 3


async def test_lazy_raise_protects_from_hidden_queries(db_session, owner):
    """Reading a relationship that wasn't loaded raises instead of a hidden query."""
    from sqlalchemy.exc import InvalidRequestError

    item = await ItemService(db_session).create(ItemCreate(name="Pen", price=10), owner=owner)
    with pytest.raises(InvalidRequestError):
        _ = item.owner
