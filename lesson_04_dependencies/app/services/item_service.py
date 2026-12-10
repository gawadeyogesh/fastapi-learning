"""
Service layer.

CHANGE in Lesson 4: this file no longer imports anything from FastAPI.
The `get_item_service` dependency moved to app/api/deps.py.
Rule: services = pure Python + DB. HTTP / DI wiring lives in the api/ layer.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.item import Item
from app.schemas.item import ItemCreate, ItemUpdate


class ItemNotFoundError(Exception):
    def __init__(self, item_id: int):
        self.item_id = item_id
        super().__init__(f"Item {item_id} not found")


class ItemService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(
        self,
        skip: int = 0,
        limit: int = 10,
        in_stock: bool | None = None,
        sort_by: str = "id",
        descending: bool = False,
    ) -> tuple[list[Item], int]:
        """Returns (items for this page, total matching rows)."""
        base = select(Item)
        if in_stock is not None:
            base = base.where(Item.in_stock == in_stock)

        # COUNT(*) over the same filters -> for "total"
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0

        column = getattr(Item, sort_by)   # safe: sort_by is validated by the dependency
        order = column.desc() if descending else column.asc()
        stmt = base.order_by(order, Item.id).offset(skip).limit(limit)
        return list(self.db.scalars(stmt)), total

    def get(self, item_id: int) -> Item:
        item = self.db.get(Item, item_id)
        if item is None:
            raise ItemNotFoundError(item_id)
        return item

    def create(self, data: ItemCreate) -> Item:
        item = Item(**data.model_dump())
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    # update/delete now receive the Item object (already loaded by a dependency)
    def update(self, item: Item, data: ItemUpdate) -> Item:
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(item, field, value)
        self.db.commit()
        self.db.refresh(item)
        return item

    def delete(self, item: Item) -> None:
        self.db.delete(item)
        self.db.commit()
