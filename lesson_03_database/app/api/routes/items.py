"""
Items router - only HTTP concerns live here:
  URLs, status codes, query validation, and turning domain errors into HTTP errors.
"""
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.schemas.item import ItemCreate, ItemRead, ItemUpdate
from app.services.item_service import ItemNotFoundError, ItemService, get_item_service

# prefix + tags are set ONCE here instead of on every route
router = APIRouter(prefix="/items", tags=["items"])


@router.get("", response_model=list[ItemRead])
def list_items(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    in_stock: bool | None = None,
    service: ItemService = Depends(get_item_service),
):
    return service.list(skip=skip, limit=limit, in_stock=in_stock)


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item_id: int = Path(ge=1), service: ItemService = Depends(get_item_service)):
    try:
        return service.get(item_id)
    except ItemNotFoundError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def create_item(payload: ItemCreate, service: ItemService = Depends(get_item_service)):
    return service.create(payload)


@router.patch("/{item_id}", response_model=ItemRead)
def update_item(
    payload: ItemUpdate,
    item_id: int = Path(ge=1),
    service: ItemService = Depends(get_item_service),
):
    try:
        return service.update(item_id, payload)
    except ItemNotFoundError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int = Path(ge=1), service: ItemService = Depends(get_item_service)):
    try:
        service.delete(item_id)
    except ItemNotFoundError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))
