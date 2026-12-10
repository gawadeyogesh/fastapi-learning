# Lesson 4 — Dependency Injection (DI) in Depth

`Depends()` first appeared in Lessons 2–3. Now we use it properly.
**Dependency injection** = a route *declares what it needs* (a DB session, the current
page, a loaded item, a valid API key) and FastAPI *creates and passes it in*.

Result: routes become 1–3 lines, logic is written **once**, and every piece
can be swapped in tests.

## What changed vs Lesson 3

```
lesson_04_dependencies/
├── app/
│   ├── api/
│   │   ├── deps.py              ← ALL reusable dependencies            [NEW]
│   │   ├── router.py            ← registers read + write routers      [CHANGED]
│   │   └── routes/
│   │       ├── items.py         ← much shorter, uses deps             [CHANGED]
│   │       └── health.py        ← uses SessionDep / SettingsDep       [CHANGED]
│   ├── schemas/common.py        ← generic Page[T] response            [NEW]
│   ├── services/item_service.py ← no FastAPI imports; returns total  [CHANGED]
│   └── core/config.py           ← page sizes + API key (SecretStr)    [CHANGED]
└── tests/
    ├── conftest.py              ← also overrides settings            [CHANGED]
    └── test_dependencies.py     ← unit tests for dependencies         [NEW]
```

### ⚠️ API changes for clients
| Before (Lesson 3) | Now (Lesson 4) |
|---|---|
| `GET /items` → `[...]` (a list) | `GET /items` → `{"items": [...], "total": 7, "skip": 0, "limit": 10}` |
| POST/PATCH/DELETE open to everyone | need header **`X-API-Key: dev-secret-key`** |
| no sorting | `?sort=name`, `?sort=-price` (minus = descending) |

In `/docs`, open the endpoint, click **Try it out**, and put the key in the `x-api-key` field.

---

## The 6 kinds of dependencies (all in `app/api/deps.py`)

### 1. `Annotated` aliases: write `Depends()` once
```python
SessionDep = Annotated[Session, Depends(get_db)]

def health_db(db: SessionDep): ...        # instead of: db: Session = Depends(get_db)
```
This is the style the FastAPI docs recommend: less repetition, and you change it in one place.

### 2. Dependency chain (sub-dependencies)
```python
def get_item_service(db: SessionDep) -> ItemService:
    return ItemService(db)
```
```
route ──needs──▶ ItemDep ──needs──▶ ItemServiceDep ──needs──▶ SessionDep ──▶ get_db()
```
FastAPI resolves the whole tree for you.

### 3. A class as a dependency: `PaginationParams`
```python
class PaginationParams:
    def __init__(self, settings: SettingsDep, skip: int = 0, limit: int | None = None): ...

PaginationDep = Annotated[PaginationParams, Depends()]
```
`__init__` arguments become **query params**. Any list endpoint (users, orders…) can
reuse it. Limits come from **settings**, not hard-coded `le=100`.

### 4. A parameterized dependency: `SortParams(allowed=...)`
```python
class SortParams:
    def __init__(self, allowed: set[str], default="id"): ...   # configure once
    def __call__(self, sort: str | None = None): ...           # runs per request

item_sorting = SortParams(allowed={"id", "name", "price", "created_at"})
```
Use this when the same logic needs **different settings for each endpoint**.
🔒 **Whitelist** the allowed fields. Never put user input straight into `getattr()` or SQL,
or someone could request `?sort=password_hash`.

### 5. "Load-or-404" dependency: `get_item_or_404`
```python
@router.get("/{item_id}")
def get_item(item: ItemDep):
    return item
```
The `try / except → 404` code was repeated 3 times in Lesson 3. Now it's written **once**.
`GET`, `PATCH` and `DELETE` all reuse it.

### 6. Guard dependency: `verify_api_key`
```python
write_router = APIRouter(prefix="/items", dependencies=[Depends(verify_api_key)])
```
* Returns nothing and only **blocks** the request (401).
* Attached to a **router**, so every write endpoint is protected and you can't forget one.
* Can also be attached to a single route or to the whole app: `FastAPI(dependencies=[...])`.
* `Header()` reads HTTP headers: the parameter `x_api_key` maps to the header `X-API-Key`.
* `secrets.compare_digest` compares in **constant time**, which prevents timing attacks.
* `SecretStr` means the key is shown as `**********` in logs and error messages.

> This is a simple machine-to-machine key. **Real user login (passwords + JWT)
> is Lesson 5.**

---

## Other important points

### Dependencies are cached per request
If the same dependency appears several times in one request, it runs **once**.
That's why the route, `get_item_service` and `get_item_or_404` all share **one DB session**
(proved in `test_dependency_is_cached_per_request`).
Use `Depends(fn, use_cache=False)` if you really need a fresh call.

### The service has no FastAPI imports anymore
`get_item_service` moved to `api/deps.py`. Rule:
* `services/` = pure Python and database code, reusable from scripts, workers and the CLI.
* `api/` = HTTP and the DI wiring.

### Generic `Page[T]`
```python
class Page(BaseModel, Generic[T]):
    items: list[T]; total: int; skip: int; limit: int
```
`Page[ItemRead]`, `Page[UserRead]`… one shape for every list. The frontend can show
"Page 2 of 7" without an extra request. `total` is counted in SQL with `COUNT(*)`
using the **same filters**.

### Overriding settings in tests
```python
app.dependency_overrides[get_settings] = lambda: Settings(api_key="test-key", _env_file=None)
```
Tests never read your real `.env`, so they give the same results on every machine and in CI.

### Dependencies can be unit-tested directly
They're just functions and classes: `SortParams(...)("-price") == ("price", True)`.

---

## Run it
```powershell
cd C:\Users\hp\Desktop\FastAPI\lesson_04_dependencies
..\.venv\Scripts\Activate.ps1
alembic upgrade head
fastapi dev app/main.py        # http://127.0.0.1:8000/docs
pytest -v                      # 15 tests
```
Try these:
* `GET /api/v1/items?sort=-price&limit=3`
* `GET /api/v1/items?sort=password` → 422 with the allowed list
* `POST /api/v1/items` without the key → 401, with `X-API-Key: dev-secret-key` → 201

## Key notes to remember
* Put reusable request logic in **dependencies**, not copy-pasted into routes.
* Prefer `Annotated[...]` aliases (`SessionDep`, `ItemDep`…).
* Use a class dependency for groups of query params, and a callable instance for configurable logic.
* Attach guards at the **router** level, so you can't forget a route.
* **Whitelist** any user input that selects columns or fields.
* Keep FastAPI out of the service layer.
* Override `get_db` **and** `get_settings` in tests.

## Practice tasks
1. Add a `name` search filter as a **class dependency** `ItemFilters(in_stock, name)`.
2. Make `verify_api_key` accept **several** keys (`API_KEYS=key1,key2` in `.env`)
   so you can rotate keys without downtime.
3. Add a `X-Request-ID` header dependency that generates a UUID when it's missing,
   and return it in the response body of `/health`.
4. Write a unit test for `get_item_or_404` that passes a fake service.

**Next — Lesson 5:** Authentication: user registration, password hashing,
JWT access tokens, `get_current_user` dependency, protected routes.
