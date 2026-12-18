"""
Items routes (async).
NEW: GET /items/{id}/prices -> converts the price using an external API.
"""
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import (
    CurrentUserDep,
    ExchangeServiceDep,
    ItemDep,
    ItemServiceDep,
    ItemSortDep,
    OwnedItemDep,
    PaginationDep,
    SettingsDep,
)
from app.schemas.common import Page
from app.schemas.error import error_responses
from app.schemas.item import CurrencyCode, ItemCreate, ItemPrices, ItemRead, ItemUpdate

# Documents the error format for every endpoint of this router in /docs
router = APIRouter(prefix="/items", tags=["items"], responses=error_responses(401, 403, 404, 422))


@router.get("", response_model=Page[ItemRead])
async def list_items(
    service: ItemServiceDep,
    page: PaginationDep,
    sorting: ItemSortDep,
    in_stock: bool | None = None,
):
    sort_by, descending = sorting
    items, total = await service.list(
        skip=page.skip, limit=page.limit, in_stock=in_stock,
        sort_by=sort_by, descending=descending,
    )
    return Page(items=items, total=total, skip=page.skip, limit=page.limit)


@router.get("/mine", response_model=Page[ItemRead])
async def list_my_items(user: CurrentUserDep, service: ItemServiceDep, page: PaginationDep):
    items, total = await service.list(skip=page.skip, limit=page.limit, owner_id=user.id)
    return Page(items=items, total=total, skip=page.skip, limit=page.limit)


@router.get("/{item_id}", response_model=ItemRead)
async def get_item(item: ItemDep):
    return item


@router.get("/{item_id}/prices", response_model=ItemPrices, responses=error_responses(502, 504))
async def get_item_prices(
    item: ItemDep,
    rates: ExchangeServiceDep,
    settings: SettingsDep,
    # ?currencies=EUR&currencies=INR   (1 to 5 codes)
    currencies: Annotated[list[CurrencyCode], Query(min_length=1, max_length=5)],
):
    unique = list(dict.fromkeys(currencies))          # remove duplicates, keep order
    # ExchangeRateError (502) / ExchangeRateTimeoutError (504) are handled globally
    converted = await rates.convert(float(item.price), settings.base_currency, unique)
    return ItemPrices(
        item_id=item.id, base_currency=settings.base_currency,
        price=float(item.price), converted=converted,
    )


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
async def create_item(payload: ItemCreate, user: CurrentUserDep, service: ItemServiceDep):
    return await service.create(payload, owner=user)


@router.patch("/{item_id}", response_model=ItemRead)
async def update_item(payload: ItemUpdate, item: OwnedItemDep, service: ItemServiceDep):
    return await service.update(item, payload)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(item: OwnedItemDep, service: ItemServiceDep):
    await service.delete(item)
