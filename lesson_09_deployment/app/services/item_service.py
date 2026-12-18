"""
Service layer for items - ASYNC version.
Every line that talks to the database now has `await`.
"""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models.item import Item
from app.models.user import User
from app.schemas.item import ItemCreate, ItemUpdate


class ItemNotFoundError(NotFoundError):
    code = "item_not_found"

    def __init__(self, item_id: int):
        self.item_id = item_id
        super().__init__(f"Item {item_id} not found", details={"item_id": item_id})


class ItemService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list(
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

        total = await self.db.scalar(select(func.count()).select_from(base.subquery())) or 0

        column = getattr(Item, sort_by)
        order = column.desc() if descending else column.asc()
        stmt = base.order_by(order, Item.id).offset(skip).limit(limit)
        # NOTE: one AsyncSession = one connection. Never run two queries on the
        # SAME session at the same time (e.g. with asyncio.gather) - do them in order.
        return list(await self.db.scalars(stmt)), total

    async def get(self, item_id: int) -> Item:
        item = await self.db.get(Item, item_id)
        if item is None:
            raise ItemNotFoundError(item_id)
        return item

    async def create(self, data: ItemCreate, owner: User) -> Item:
        item = Item(**data.model_dump(), owner_id=owner.id)
        self.db.add(item)
        await self.db.commit()
        await self.db.refresh(item)
        return item

    async def update(self, item: Item, data: ItemUpdate) -> Item:
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(item, field, value)
        await self.db.commit()
        await self.db.refresh(item)
        return item

    async def delete(self, item: Item) -> None:
        await self.db.delete(item)   # AsyncSession.delete IS async
        await self.db.commit()

    @staticmethod
    def can_modify(item: Item, user: User) -> bool:
        return user.is_superuser or item.owner_id == user.id
