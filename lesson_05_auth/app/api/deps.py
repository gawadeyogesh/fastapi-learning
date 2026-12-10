"""
All reusable dependencies.

NEW in Lesson 5:
  * oauth2_scheme        -> reads "Authorization: Bearer <token>" header
  * get_current_user     -> token -> User (or 401)          [AUTHENTICATION]
  * get_current_superuser-> User must be admin (or 403)     [AUTHORIZATION]
  * get_owned_item       -> item must belong to user (403)  [AUTHORIZATION]
  * the API-key guard from Lesson 4 is REPLACED by real user login
"""
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import InvalidTokenError, decode_access_token
from app.db.session import get_db
from app.models.item import Item
from app.models.user import User
from app.services.item_service import ItemNotFoundError, ItemService
from app.services.user_service import UserService

SessionDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------
def get_item_service(db: SessionDep) -> ItemService:
    return ItemService(db)


def get_user_service(db: SessionDep) -> UserService:
    return UserService(db)


ItemServiceDep = Annotated[ItemService, Depends(get_item_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]


# ---------------------------------------------------------------------------
# AUTHENTICATION - "who are you?"
# ---------------------------------------------------------------------------
# tokenUrl tells Swagger UI where to send username/password for the
# "Authorize" button. It must match the login route path.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{get_settings().api_v1_prefix}/auth/login")

credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},   # required by the HTTP spec for 401
)


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],   # 401 automatically if header missing
    settings: SettingsDep,
    users: UserServiceDep,
) -> User:
    try:
        payload = decode_access_token(token, settings)
        user_id = int(payload["sub"])
    except (InvalidTokenError, ValueError):
        raise credentials_exception
    user = users.get(user_id)
    # Token is valid but user deleted or disabled -> reject.
    # (This DB lookup is why disabling a user takes effect immediately.)
    if user is None or not user.is_active:
        raise credentials_exception
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


# ---------------------------------------------------------------------------
# AUTHORIZATION - "are you allowed to do this?"
# ---------------------------------------------------------------------------
def get_current_superuser(user: CurrentUserDep) -> User:
    if not user.is_superuser:
        # 403 = we know who you are, but you're not allowed. (401 = we don't know who you are)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin privileges required")
    return user


SuperUserDep = Annotated[User, Depends(get_current_superuser)]


# ---------------------------------------------------------------------------
# Pagination & sorting (from Lesson 4)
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
# Items: load-or-404, and load-and-check-ownership
# ---------------------------------------------------------------------------
def get_item_or_404(item_id: Annotated[int, Path(ge=1)], service: ItemServiceDep) -> Item:
    try:
        return service.get(item_id)
    except ItemNotFoundError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))


ItemDep = Annotated[Item, Depends(get_item_or_404)]


def get_owned_item(item: ItemDep, user: CurrentUserDep) -> Item:
    """Item must exist (404) AND belong to the current user or user is admin (403)."""
    if not ItemService.can_modify(item, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not own this item")
    return item


OwnedItemDep = Annotated[Item, Depends(get_owned_item)]
