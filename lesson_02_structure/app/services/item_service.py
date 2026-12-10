"""
Service layer = BUSINESS LOGIC.

Routes should be thin: receive the request -> call a service -> return result.
The service knows nothing about HTTP. Benefits:
  * the same logic can be reused (CLI scripts, background jobs, other routes)
  * easy to unit-test without HTTP
  * in Lesson 3 we swap the dict for a real database HERE ONLY,
    and the routes do not change at all.
"""
from app.schemas.item import ItemCreate, ItemRead, ItemUpdate


class ItemNotFoundError(Exception):
    """Domain error - the route layer translates it into HTTP 404."""

    def __init__(self, item_id: int):
        self.item_id = item_id
        super().__init__(f"Item {item_id} not found")


class ItemService:
    def __init__(self) -> None:
        self._db: dict[int, ItemRead] = {}
        self._next_id = 1

    def list(self, skip: int = 0, limit: int = 10, in_stock: bool | None = None) -> list[ItemRead]:
        items = list(self._db.values())
        if in_stock is not None:
            items = [i for i in items if i.in_stock == in_stock]
        return items[skip : skip + limit]

    def get(self, item_id: int) -> ItemRead:
        item = self._db.get(item_id)
        if item is None:
            raise ItemNotFoundError(item_id)
        return item

    def create(self, data: ItemCreate) -> ItemRead:
        item = ItemRead(id=self._next_id, **data.model_dump())
        self._db[item.id] = item
        self._next_id += 1
        return item

    def update(self, item_id: int, data: ItemUpdate) -> ItemRead:
        item = self.get(item_id)
        updated = item.model_copy(update=data.model_dump(exclude_unset=True))
        self._db[item_id] = updated
        return updated

    def delete(self, item_id: int) -> None:
        if self._db.pop(item_id, None) is None:
            raise ItemNotFoundError(item_id)


# One shared instance for the app (replaced by a DB session in Lesson 3)
_item_service = ItemService()


def get_item_service() -> ItemService:
    """Used with Depends() in routes. Tests can override this (see conftest.py)."""
    return _item_service
