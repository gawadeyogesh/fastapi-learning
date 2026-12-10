"""
ALL reusable dependencies in one place.

Kinds of dependencies shown here:
  1. Annotated type aliases           -> SessionDep, SettingsDep, ItemServiceDep
  2. Dependency chain (sub-dependency)-> get_item_service needs get_db
  3. Class as a dependency            -> PaginationParams
  4. Parameterized (callable instance)-> SortParams(allowed=...)
  5. "Load-or-404" dependency         -> get_item_or_404
  6. Security / guard dependency      -> verify_api_key (used without a return value)
"""
import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.item import Item
from app.services.item_service import ItemNotFoundError, ItemService

# ---------------------------------------------------------------------------
# 1. Annotated aliases - write the Depends() ONCE, reuse everywhere.
#    `db: SessionDep` == `db: Session = Depends(get_db)`
#    This is the style the FastAPI docs recommend today.
# ---------------------------------------------------------------------------
SessionDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# ---------------------------------------------------------------------------
# 2. Dependency chain: route -> get_item_service -> get_db
# ---------------------------------------------------------------------------
def get_item_service(db: SessionDep) -> ItemService:
    return ItemService(db)


ItemServiceDep = Annotated[ItemService, Depends(get_item_service)]


# ---------------------------------------------------------------------------
# 3. CLASS as a dependency.
#    FastAPI inspects __init__ args and reads them as query params.
#    Every list endpoint (items, users, orders...) can reuse this.
# ---------------------------------------------------------------------------
class PaginationParams:
    def __init__(
        self,
        settings: SettingsDep,                      # a dependency can use other deps!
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


PaginationDep = Annotated[PaginationParams, Depends()]   # Depends() with no arg = use the type


# ---------------------------------------------------------------------------
# 4. PARAMETERIZED dependency: an object with __call__.
#    Configure it once per endpoint: SortParams(allowed={"name", "price"})
# ---------------------------------------------------------------------------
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
        # WHITELIST: never pass user input straight into getattr/SQL
        if field not in self.allowed:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Cannot sort by '{field}'. Allowed: {sorted(self.allowed)}",
            )
        return field, descending


item_sorting = SortParams(allowed={"id", "name", "price", "created_at"})
ItemSortDep = Annotated[tuple[str, bool], Depends(item_sorting)]


# ---------------------------------------------------------------------------
# 5. "Load-or-404": the 404 logic is written ONCE, not in every route.
# ---------------------------------------------------------------------------
def get_item_or_404(
    item_id: Annotated[int, Path(ge=1)],
    service: ItemServiceDep,
) -> Item:
    try:
        return service.get(item_id)
    except ItemNotFoundError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))


ItemDep = Annotated[Item, Depends(get_item_or_404)]


# ---------------------------------------------------------------------------
# 6. GUARD dependency: returns nothing, only blocks bad requests.
#    Attach with  dependencies=[Depends(verify_api_key)]  on a route/router/app.
# ---------------------------------------------------------------------------
def verify_api_key(
    settings: SettingsDep,
    x_api_key: Annotated[str | None, Header(description="API key for write operations")] = None,
) -> None:
    # Header param `x_api_key` reads the HTTP header "X-API-Key"
    # compare_digest = constant-time comparison -> prevents timing attacks
    if x_api_key is None or not secrets.compare_digest(
        x_api_key, settings.api_key.get_secret_value()
    ):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid or missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )
