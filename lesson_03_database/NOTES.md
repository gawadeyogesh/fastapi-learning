# Lesson 3 — Real Database: SQLAlchemy 2.0 + Alembic

Lesson 2 kept items in a Python `dict` → **all data was lost on restart**.
Lesson 3 stores them in a real database. Same API, same URLs, but the data
is now saved permanently.

* **SQLAlchemy 2.0** – the ORM: work with tables as Python classes.
* **Alembic** – migrations: version control for your database schema.
* **SQLite** by default (a single file, zero setup). Switch to **PostgreSQL** in production
  by changing only `DATABASE_URL`.

## What changed vs Lesson 2

```
lesson_03_database/
├── app/
│   ├── core/config.py          ← + DATABASE_URL, DB_ECHO            [CHANGED]
│   ├── db/
│   │   ├── base.py             ← Base class + TimestampMixin        [NEW]
│   │   └── session.py          ← engine, SessionLocal, get_db()     [NEW]
│   ├── models/
│   │   ├── __init__.py         ← imports all models                 [NEW]
│   │   └── item.py             ← Item table (ORM model)             [NEW]
│   ├── schemas/item.py         ← + from_attributes, timestamps      [CHANGED]
│   ├── services/item_service.py← uses the DB session                [CHANGED]
│   └── api/routes/health.py    ← + /health/db                       [CHANGED]
│   (api/routes/items.py        ← UNCHANGED - thanks to the service layer!)
├── alembic/
│   ├── env.py                  ← links Alembic to our settings/models [NEW]
│   └── versions/…_create_items_table.py ← first migration            [NEW]
├── alembic.ini                                                      [NEW]
└── tests/conftest.py           ← in-memory test DB per test         [CHANGED]
```

## Request flow now

```
Request ─▶ route ─▶ Depends(get_item_service) ─▶ Depends(get_db)
                         │                            │ opens Session
                         ▼                            ▼
                    ItemService(db) ──SQL──▶  Database (app.db / PostgreSQL)
Response ◀─ ItemRead (Pydantic reads the ORM object) ◀─┘ session closed in `finally`
```

## Key concepts

### 1. Model vs Schema — the most common beginner confusion
| | `models/item.py` | `schemas/item.py` |
|---|---|---|
| Library | SQLAlchemy | Pydantic |
| Describes | a **table** in the DB | **JSON** in/out of the API |
| Example | `price: Numeric(10, 2)` | `price: float = Field(gt=0)` |

They look similar but have different jobs. Keep both.

### 2. SQLAlchemy 2.0 typed models
```python
class Item(TimestampMixin, Base):
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    price: Mapped[float] = mapped_column(Numeric(10, 2))   # money → Numeric, not Float
```
* `Mapped[str]` → NOT NULL; `Mapped[str | None]` → nullable.
* `index=True` → faster search on `name`.
* `TimestampMixin` adds `created_at` / `updated_at` to every table (standard practice).

### 3. Engine vs Session
* **Engine** = a pool of DB connections. Created **once** when the app starts.
* **Session** = one unit of work. Created **once per request**, then closed.

```python
def get_db():
    db = SessionLocal()
    try:
        yield db          # route runs here
    finally:
        db.close()        # ALWAYS runs, even on errors → no leaked connections
```
A dependency with `yield` = setup before, cleanup after.

### 4. Dependency chain
```python
def get_item_service(db: Session = Depends(get_db)) -> ItemService:
    return ItemService(db)
```
FastAPI resolves `get_db` → passes it to `get_item_service` → passes that to the
route. Override `get_db` in tests and **everything** uses the test DB.

### 5. SQLAlchemy 2.0 query style
```python
stmt = select(Item).where(Item.in_stock == True).offset(skip).limit(limit)
items = db.scalars(stmt).all()
item  = db.get(Item, item_id)                  # by primary key
db.add(item); db.commit(); db.refresh(item)    # insert
```
Pagination now happens **in the database** (`OFFSET/LIMIT`). It no longer loads every row into Python.
> Old 1.x style `db.query(Item).filter(...)` still works but is legacy, so use `select()`.

### 6. `from_attributes=True`
Lets Pydantic build `ItemRead` from an ORM object (`item.name`) and not only from a
dict. Without it, `response_model=ItemRead` fails on SQLAlchemy objects.

### 7. Alembic migrations — why not `create_all()`?
`Base.metadata.create_all()` only **creates missing tables**. It can't add a column
to an existing table, rename one or roll back changes. In production you need a
**history** of schema changes that runs the same way on every server, and Alembic provides it.

Workflow every time you change a model:
```powershell
# 1. edit app/models/... (e.g. add a column)
alembic revision --autogenerate -m "add description to items"   # 2. generate
#   3. OPEN AND READ the generated file in alembic/versions/ (autogenerate is not perfect!)
alembic upgrade head          # 4. apply
alembic downgrade -1          # undo the last migration (if needed)
alembic current               # which version is the DB at?
alembic history               # list all migrations
alembic check                 # do models and migrations match? (useful in CI)
```
✅ Commit migration files to git. They are code.
❌ Never edit a migration that has already run on production. Create a new one instead.

### 8. Health checks: liveness vs readiness
* `/api/v1/health` → the process is alive.
* `/api/v1/health/db` → the app can actually reach the DB (returns `503` if not).
Kubernetes and load balancers use these to restart the app or stop sending it traffic.

### 9. Test database
Tests use **in-memory SQLite**, with fresh tables for each test, so your real `app.db` is never touched.
`StaticPool` makes all sessions share one connection, so they all see the same
in-memory database.

## ⚠️ Bug we hit while writing this lesson (good to know!)
```python
from app.main import app      # app = the FastAPI object
import app.models             # ❌ rebinds `app` → now it's the PACKAGE!
app.dependency_overrides      # AttributeError: module 'app' has no attribute...
```
Fix: `from app import models` (doesn't rebind `app`). Lesson: don't name a variable
the same as your top-level package, or be careful with `import x.y`.

## Run it
```powershell
cd C:\Users\hp\Desktop\FastAPI\lesson_03_database
..\.venv\Scripts\Activate.ps1
alembic upgrade head          # create tables in app.db (first time / after pulling new migrations)
fastapi dev app/main.py       # http://127.0.0.1:8000/docs
pytest -v                     # 6 tests
```
Create some items in `/docs`, **stop and restart the server**, and the items are still there.
Set `DB_ECHO=true` in `.env` to see every SQL query printed.

### Switching to PostgreSQL (optional)
```powershell
pip install "psycopg[binary]"
# .env
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/items
alembic upgrade head
```
No code changes are needed.

## Key notes to remember
* Model = table, Schema = API JSON. Keep them separate.
* One session per request, always closed (`yield` + `finally`).
* Schema changes go **only** through Alembic; review every autogenerated file.
* Use `Numeric` for money, add `index=True` on columns you search, and add timestamps to every table.
* Paginate in SQL, never in Python.
* Tests get their own throwaway database.

## Practice tasks
1. Add `description: Mapped[str | None] = mapped_column(String(500))` to `Item`,
   update the schemas, then generate and apply a migration. Check it with `alembic history`.
2. Run `alembic downgrade -1` then `alembic upgrade head` and watch what happens.
3. Add a search filter `?name=lap` using `Item.name.ilike(f"%{name}%")`.
4. Make `name` unique (`unique=True`), migrate, and return **409 Conflict** when
   creating a duplicate (catch `sqlalchemy.exc.IntegrityError` in the service).

**Next — Lesson 4:** Dependency Injection in depth (`Depends`, sub-dependencies,
classes as dependencies, shared pagination, request-scoped logic).
