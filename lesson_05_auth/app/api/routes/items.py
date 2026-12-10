"""
Items routes.
  * Reading is public.
  * Creating needs a logged-in user (owner = that user).
  * Updating / deleting needs the OWNER (or a superuser).
"""
from fastapi import APIRouter, status

from app.api.deps import (
    CurrentUserDep,
    ItemDep,
    ItemServiceDep,
    ItemSortDep,
    OwnedItemDep,
    PaginationDep,
)
from app.schemas.common import Page
from app.schemas.item import ItemCreate, ItemRead, ItemUpdate

router = APIRouter(prefix="/items", tags=["items"])


@router.get("", response_model=Page[ItemRead])
def list_items(
    service: ItemServiceDep,
    page: PaginationDep,
    sorting: ItemSortDep,
    in_stock: bool | None = None,
):
    sort_by, descending = sorting
    items, total = service.list(
        skip=page.skip, limit=page.limit, in_stock=in_stock,
        sort_by=sort_by, descending=descending,
    )
    return Page(items=items, total=total, skip=page.skip, limit=page.limit)


# NOTE: "/mine" must be declared BEFORE "/{item_id}", otherwise FastAPI would
# try to parse "mine" as an item_id. Routes are matched in order.
@router.get("/mine", response_model=Page[ItemRead])
def list_my_items(user: CurrentUserDep, service: ItemServiceDep, page: PaginationDep):
    items, total = service.list(skip=page.skip, limit=page.limit, owner_id=user.id)
    return Page(items=items, total=total, skip=page.skip, limit=page.limit)


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item: ItemDep):
    return item


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def create_item(payload: ItemCreate, user: CurrentUserDep, service: ItemServiceDep):
    return service.create(payload, owner=user)


@router.patch("/{item_id}", response_model=ItemRead)
def update_item(payload: ItemUpdate, item: OwnedItemDep, service: ItemServiceDep):
    return service.update(item, payload)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item: OwnedItemDep, service: ItemServiceDep):
    service.delete(item)
