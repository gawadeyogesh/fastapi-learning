# Lesson 2 — Production Project Structure

In Lesson 1 everything was in **one file**. That is fine for learning but breaks
down in real projects (thousands of lines, many developers, merge conflicts).
Lesson 2 has the **same Items API**, reorganised the way real companies do it.

## Folder layout

```
lesson_02_structure/
├── app/
│   ├── main.py               ← creates the app (app factory)
│   ├── core/
│   │   └── config.py         ← settings from env vars / .env       [NEW]
│   ├── api/
│   │   ├── router.py         ← collects all routers                [NEW]
│   │   └── routes/
│   │       ├── health.py     ← /health endpoint
│   │       └── items.py      ← /items endpoints (HTTP only)
│   ├── schemas/
│   │   └── item.py           ← Pydantic models (in/out shapes)
│   └── services/
│       └── item_service.py   ← business logic                       [NEW]
├── tests/
│   ├── conftest.py           ← shared fixtures                      [NEW]
│   ├── test_items.py         ← API tests (via HTTP)
│   └── test_item_service.py  ← unit tests (no HTTP)                 [NEW]
├── .env.example              ← template of config (committed)
├── .env                      ← real config (NOT committed)
└── pytest.ini
```

## Request flow

```
Client ──HTTP──▶ routes/items.py ──▶ services/item_service.py ──▶ storage (dict → DB in Lesson 3)
                  (validate, status    (business rules,
                   codes, HTTP errors)  no HTTP knowledge)
                        ▲
                  schemas/item.py (shapes used by both)
```

## What is new — and why

### 1. `APIRouter` — split endpoints into files
```python
router = APIRouter(prefix="/items", tags=["items"])

@router.get("")          # becomes GET /api/v1/items
```
Each feature (items, users, orders…) gets its own file. `prefix` and `tags`
are written once instead of on every route.

### 2. API versioning — `/api/v1/...`
```python
app.include_router(api_router, prefix="/api/v1")
```
When you must make a breaking change later, you add `/api/v2` and old mobile
apps/clients on `/api/v1` keep working.
> ⚠️ URLs changed: `/items` → `/api/v1/items`, `/health` → `/api/v1/health`.

### 3. Settings with `pydantic-settings` (`core/config.py`)
```python
class Settings(BaseSettings):
    app_name: str = "Items API"
    debug: bool = False
```
* Values come from **environment variables** or the `.env` file.
* Types are validated: `DEBUG=yes` → `True`, `DEBUG=abc` → error at startup
  (fail fast instead of a strange bug at 2 AM).
* `@lru_cache` → the `.env` file is read only once.
* **Never commit `.env`** (it will contain passwords/secrets later).
  Commit `.env.example` so teammates know which variables exist.

Try it:
```powershell
$env:ENVIRONMENT="production"; fastapi dev app/main.py   # /docs is now hidden
Remove-Item Env:ENVIRONMENT
```

### 4. Service layer (`services/item_service.py`)
Routes are now **thin**: receive request → call service → return result.
The service contains the logic and knows nothing about HTTP.
* It raises a **domain error** `ItemNotFoundError`; the route converts it to `404`.
* In Lesson 3 we replace the in-memory dict with a database **only inside the
  service** — routes won't change.

### 5. Schema inheritance (`schemas/item.py`)
```python
class ItemBase(BaseModel): name, price, in_stock
class ItemCreate(ItemBase): ...
class ItemRead(ItemBase):  id: int
```
Shared fields are written once → no copy-paste mistakes.

### 6. App factory — `create_app()`
The app is built inside a function, so tests or different environments can
build fresh apps with different settings.

### 7. First look at `Depends()` (full lesson in Lesson 4)
```python
def get_item(item_id: int, service: ItemService = Depends(get_item_service)):
```
FastAPI calls `get_item_service()` and passes the result in. Because of this,
tests can **swap** the real dependency for another one:
```python
app.dependency_overrides[get_item_service] = lambda: ItemService()
```
That's how every test in `conftest.py` gets a clean, empty store.

### 8. Two kinds of tests
| File | Type | Speed | Tests |
|------|------|-------|-------|
| `test_item_service.py` | Unit | very fast | logic only |
| `test_items.py` | API / integration | fast | URL + validation + status codes |

## Run it
```powershell
cd C:\Users\hp\Desktop\FastAPI\lesson_02_structure
..\.venv\Scripts\Activate.ps1
fastapi dev app/main.py        # → http://127.0.0.1:8000/docs
pytest -v                      # 6 tests
```

## Key notes to remember
* **One responsibility per layer**: routes = HTTP, services = logic, schemas = data shape.
* **Config from environment**, never hard-coded. `.env` ignored by git.
* **Version your API** from day one.
* **Tests must be isolated** — no test should depend on another one's data.
* Imports always start from the package root: `from app.schemas.item import ...`

## Practice tasks
1. Add a `users` feature: `schemas/user.py`, `services/user_service.py`,
   `routes/users.py` (create + list + get), register it in `api/router.py`.
2. Add a setting `max_page_size: int = 100` and use it instead of `le=100`.
3. Write one unit test and one API test for your users feature.

**Next — Lesson 3:** real database with SQLAlchemy 2.0 + Alembic migrations.
