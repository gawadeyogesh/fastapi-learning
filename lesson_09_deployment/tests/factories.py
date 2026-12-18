"""
TEST DATA FACTORIES.

Problem: every test needs users and items, and copy-pasting
    {"email": "x@example.com", "password": "...", "full_name": "..."}
everywhere is noisy and breaks when a field is added.

Solution: one place that builds VALID data with UNIQUE values. Tests only
mention what matters for THAT test:

    user = await create_user(db)                          # any valid user
    admin = await create_user(db, is_superuser=True)      # only the important part
    item = await create_item(db, owner=user, price=5)     # only the important part
"""
from itertools import count
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import Item
from app.models.user import User
from app.schemas.item import ItemCreate
from app.schemas.user import UserCreate
from app.services.item_service import ItemService
from app.services.user_service import UserService

DEFAULT_PASSWORD = "Str0ngPassw0rd!"
_sequence = count(1)   # unique number for every object -> no duplicate emails


# ---------------- plain data (dicts) - for API request bodies ----------------
def user_data(**overrides: Any) -> dict[str, Any]:
    n = next(_sequence)
    return {"email": f"user{n}@example.com", "password": DEFAULT_PASSWORD, "full_name": f"User {n}"} | overrides


def item_data(**overrides: Any) -> dict[str, Any]:
    n = next(_sequence)
    return {"name": f"Item {n}", "price": float(10 + n), "in_stock": True} | overrides


# ---------------- saved objects - through the SERVICE layer ----------------
# Using the real services (not raw INSERTs) means factories follow the same
# rules as the app: emails lower-cased, passwords hashed, etc.
async def create_user(db: AsyncSession, *, is_superuser: bool = False, **overrides: Any) -> User:
    return await UserService(db).create(UserCreate(**user_data(**overrides)), is_superuser=is_superuser)


async def create_item(db: AsyncSession, *, owner: User | None = None, **overrides: Any) -> Item:
    if owner is None:
        owner = await create_user(db)
    return await ItemService(db).create(ItemCreate(**item_data(**overrides)), owner=owner)


async def create_items(db: AsyncSession, n: int, *, owner: User | None = None, **overrides: Any) -> list[Item]:
    owner = owner or await create_user(db)
    return [await create_item(db, owner=owner, **overrides) for _ in range(n)]
