"""
Service layer for items.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.item import Item
from app.models.user import User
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
        owner_id: int | None = None,
    ) -> tuple[list[Item], int]:
        base = select(Item)
        if in_stock is not None:
            base = base.where(Item.in_stock == in_stock)
        if owner_id is not None:
            base = base.where(Item.owner_id == owner_id)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0

        column = getattr(Item, sort_by)
        order = column.desc() if descending else column.asc()
        stmt = base.order_by(order, Item.id).offset(skip).limit(limit)
        return list(self.db.scalars(stmt)), total

    def get(self, item_id: int) -> Item:
        item = self.db.get(Item, item_id)
        if item is None:
            raise ItemNotFoundError(item_id)
        return item

    def create(self, data: ItemCreate, owner: User) -> Item:
        item = Item(**data.model_dump(), owner_id=owner.id)
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    def update(self, item: Item, data: ItemUpdate) -> Item:
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(item, field, value)
        self.db.commit()
        self.db.refresh(item)
        return item

    def delete(self, item: Item) -> None:
        self.db.delete(item)
        self.db.commit()

    @staticmethod
    def can_modify(item: Item, user: User) -> bool:
        """AUTHORIZATION rule: owner or superuser."""
        return user.is_superuser or item.owner_id == user.id
