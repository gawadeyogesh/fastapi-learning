"""
Items routes - compare with Lesson 3: no try/except, no repeated Depends(...),
no repeated Query(...) validation. All of that moved into reusable dependencies.
"""
from fastapi import APIRouter, Depends, status

from app.api.deps import (
    ItemDep,
    ItemServiceDep,
    ItemSortDep,
    PaginationDep,
    verify_api_key,
)
from app.schemas.common import Page
from app.schemas.item import ItemCreate, ItemRead, ItemUpdate

router = APIRouter(prefix="/items", tags=["items"])


# ---------------- public (read) endpoints ----------------
@router.get("", response_model=Page[ItemRead])
def list_items(
    service: ItemServiceDep,
    page: PaginationDep,
    sorting: ItemSortDep,
    in_stock: bool | None = None,
):
    sort_by, descending = sorting
    items, total = service.list(
        skip=page.skip,
        limit=page.limit,
        in_stock=in_stock,
        sort_by=sort_by,
        descending=descending,
    )
    return Page(items=items, total=total, skip=page.skip, limit=page.limit)


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item: ItemDep):
    # The dependency already loaded the item (or returned 404). Nothing left to do!
    return item


# ---------------- protected (write) endpoints ----------------
# A SECOND router for write operations: the guard is attached ONCE for all of them.
write_router = APIRouter(
    prefix="/items",
    tags=["items"],
    dependencies=[Depends(verify_api_key)],
)


@write_router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def create_item(payload: ItemCreate, service: ItemServiceDep):
    return service.create(payload)


@write_router.patch("/{item_id}", response_model=ItemRead)
def update_item(payload: ItemUpdate, item: ItemDep, service: ItemServiceDep):
    return service.update(item, payload)


@write_router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item: ItemDep, service: ItemServiceDep):
    service.delete(item)
