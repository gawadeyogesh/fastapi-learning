"""
Service layer - now backed by a REAL database.

Notice: the public methods (list/get/create/update/delete) are the same as
Lesson 2, so the routes needed almost no change. That's the payoff of layers.
"""
from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.item import Item
from app.schemas.item import ItemCreate, ItemUpdate


class ItemNotFoundError(Exception):
    def __init__(self, item_id: int):
        self.item_id = item_id
        super().__init__(f"Item {item_id} not found")


class ItemService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self, skip: int = 0, limit: int = 10, in_stock: bool | None = None) -> list[Item]:
        # SQLAlchemy 2.0 style: build a SELECT, then execute it
        stmt = select(Item).order_by(Item.id).offset(skip).limit(limit)
        if in_stock is not None:
            stmt = stmt.where(Item.in_stock == in_stock)
        # Pagination happens IN THE DATABASE (OFFSET/LIMIT), not in Python
        return list(self.db.scalars(stmt))

    def get(self, item_id: int) -> Item:
        item = self.db.get(Item, item_id)   # lookup by primary key
        if item is None:
            raise ItemNotFoundError(item_id)
        return item

    def create(self, data: ItemCreate) -> Item:
        item = Item(**data.model_dump())
        self.db.add(item)
        self.db.commit()       # write to DB (transaction)
        self.db.refresh(item)  # reload -> get id, created_at from the DB
        return item

    def update(self, item_id: int, data: ItemUpdate) -> Item:
        item = self.get(item_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(item, field, value)
        self.db.commit()
        self.db.refresh(item)
        return item

    def delete(self, item_id: int) -> None:
        item = self.get(item_id)
        self.db.delete(item)
        self.db.commit()


def get_item_service(db: Session = Depends(get_db)) -> ItemService:
    """
    Dependency CHAIN: FastAPI first runs get_db() -> session,
    then passes it here -> ItemService(session) -> into the route.
    """
    return ItemService(db)
