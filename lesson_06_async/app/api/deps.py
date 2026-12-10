"""
All reusable dependencies - ASYNC version.

Rule of thumb for dependencies & routes:
  * does it `await` something (DB, HTTP)?          -> async def
  * pure & fast (no I/O)?                           -> async def is fine (no thread needed)
  * calls BLOCKING code you can't make async?       -> plain def (FastAPI runs it in a thread)
"""
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, Path, Query, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import InvalidTokenError, decode_access_token
from app.db.session import get_db
from app.models.item import Item
from app.models.user import User
from app.services.email_service import EmailSender, get_email_sender
from app.services.exchange_service import ExchangeRateService
from app.services.item_service import ItemNotFoundError, ItemService
from app.services.user_service import UserService

SessionDep = Annotated[AsyncSession, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]


# ---------------------------------------------------------------------------
# Shared HTTP client (created ONCE in lifespan, see main.py)
# ---------------------------------------------------------------------------
def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client


HttpClientDep = Annotated[httpx.AsyncClient, Depends(get_http_client)]


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------
async def get_item_service(db: SessionDep) -> ItemService:
    return ItemService(db)


async def get_user_service(db: SessionDep) -> UserService:
    return UserService(db)


async def get_exchange_service(client: HttpClientDep, settings: SettingsDep) -> ExchangeRateService:
    return ExchangeRateService(client, settings.exchange_api_url)


ItemServiceDep = Annotated[ItemService, Depends(get_item_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
ExchangeServiceDep = Annotated[ExchangeRateService, Depends(get_exchange_service)]


# ---------------------------------------------------------------------------
# AUTHENTICATION
# ---------------------------------------------------------------------------
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{get_settings().api_v1_prefix}/auth/login")

credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    settings: SettingsDep,
    users: UserServiceDep,
) -> User:
    try:
        payload = decode_access_token(token, settings)
        user_id = int(payload["sub"])
    except (InvalidTokenError, ValueError):
        raise credentials_exception
    user = await users.get(user_id)
    if user is None or not user.is_active:
        raise credentials_exception
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def get_current_superuser(user: CurrentUserDep) -> User:
    if not user.is_superuser:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin privileges required")
    return user


SuperUserDep = Annotated[User, Depends(get_current_superuser)]


# ---------------------------------------------------------------------------
# Pagination & sorting (unchanged - pure, fast)
# ---------------------------------------------------------------------------
class PaginationParams:
    def __init__(
        self,
        settings: SettingsDep,
        skip: Annotated[int, Query(ge=0, description="Rows to skip")] = 0,
        limit: Annotated[int | None, Query(ge=1, description="Page size")] = None,
    ):
        if limit is None:
            limit = settings.default_page_size
        if limit > settings.max_page_size:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"limit must be <= {settings.max_page_size}",
            )
        self.skip = skip
        self.limit = limit


PaginationDep = Annotated[PaginationParams, Depends()]


class SortParams:
    def __init__(self, allowed: set[str], default: str = "id"):
        self.allowed = allowed
        self.default = default

    def __call__(
        self,
        sort: Annotated[
            str | None,
            Query(description="Field to sort by. Prefix with '-' for descending, e.g. -price"),
        ] = None,
    ) -> tuple[str, bool]:
        value = sort or self.default
        descending = value.startswith("-")
        field = value.lstrip("-")
        if field not in self.allowed:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Cannot sort by '{field}'. Allowed: {sorted(self.allowed)}",
            )
        return field, descending


item_sorting = SortParams(allowed={"id", "name", "price", "created_at"})
ItemSortDep = Annotated[tuple[str, bool], Depends(item_sorting)]


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------
async def get_item_or_404(item_id: Annotated[int, Path(ge=1)], service: ItemServiceDep) -> Item:
    try:
        return await service.get(item_id)
    except ItemNotFoundError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))


ItemDep = Annotated[Item, Depends(get_item_or_404)]


async def get_owned_item(item: ItemDep, user: CurrentUserDep) -> Item:
    if not ItemService.can_modify(item, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not own this item")
    return item


OwnedItemDep = Annotated[Item, Depends(get_owned_item)]
