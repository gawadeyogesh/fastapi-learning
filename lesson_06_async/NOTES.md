# Lesson 6 — Async: `async def`, Async SQLAlchemy, httpx, Background Tasks, Lifespan

Up to Lesson 5 everything was **synchronous**: while a request waited for the database,
its thread just sat there. Lesson 6 converts the whole app to **async**, so one process can
handle **many requests at once** while they wait for the database, other APIs or email providers.

Same API as Lesson 5, plus:
* `GET /items/{id}/prices?currencies=EUR&currencies=INR` → calls a **real external API**
* Registration sends a **welcome email in the background**
* `/demo/...` endpoints that **show** how async behaves (not mounted in production)

## The big idea in one picture

```
SYNC (one worker thread per request)       ASYNC (one event loop, many requests)
Req A ████████░░░░░░░░████                 Req A ███░░░░░░░░░░███
Req B          (waits for a thread)        Req B    ███░░░░░░░░░░███
                                           Req C       ███░░░░░░░░░░███
█ = working   ░ = waiting for DB/network   ← while A waits, the loop serves B and C
```
Async helps when your app **waits** (I/O): DB, HTTP calls, files, email.
It does **not** make CPU work (hashing, image processing) faster.

## Proved with real timings (5 requests at the same time, each waits 0.5 s)

```
5 concurrent requests to /async-sleep   took 0.60 s   ✅ await asyncio.sleep
5 concurrent requests to /sync-sleep    took 0.53 s   ✅ def → FastAPI runs it in a thread pool
5 concurrent requests to /blocking-bad  took 2.58 s   ❌ time.sleep inside async def
```
Try it yourself: start the server, then run `python scripts/concurrency_demo.py`.

## The golden rule: `def` or `async def`?

| Your function… | Use | Why |
|---|---|---|
| `await`s async libraries (AsyncSession, httpx.AsyncClient) | `async def` | Runs on the event loop and gives way to other requests while it waits |
| calls **blocking** code (`requests`, `time.sleep`, sync DB driver, heavy CPU) | plain `def` | FastAPI runs it in a **thread pool** automatically |
| needs both | `async def` + `await anyio.to_thread.run_sync(blocking_fn, ...)` | Moves only the blocking part to a thread |
| ❌ `async def` calling blocking code directly | **never** | Freezes the whole event loop, so every user waits (the 2.58 s line above) |

That's why **Argon2 password hashing** (deliberately slow CPU work) now runs in a thread:
```python
async def hash_password_async(plain: str) -> str:
    return await to_thread.run_sync(hash_password, plain)
```

## What changed vs Lesson 5

```
lesson_06_async/
├── app/
│   ├── main.py                     ← lifespan (startup/shutdown), shared httpx client  [CHANGED]
│   ├── core/config.py              ← async DB URL, EXCHANGE_API_URL, HTTP timeout      [CHANGED]
│   ├── core/security.py            ← hash/verify in a thread (…_async)                 [CHANGED]
│   ├── db/session.py               ← create_async_engine, AsyncSession                 [CHANGED]
│   ├── models/*.py                 ← relationships lazy="raise"                        [CHANGED]
│   ├── services/item_service.py    ← every DB call awaited                             [CHANGED]
│   ├── services/user_service.py    ← async + hashing in thread                         [CHANGED]
│   ├── services/exchange_service.py← httpx calls, timeouts, asyncio.gather             [NEW]
│   ├── services/email_service.py   ← fake email sender for background tasks            [NEW]
│   ├── schemas/item.py             ← CurrencyCode type, ItemPrices                     [CHANGED]
│   ├── api/deps.py                 ← async deps, HttpClientDep, ExchangeServiceDep     [CHANGED]
│   ├── api/routes/*.py             ← async def everywhere; /prices; email on register  [CHANGED]
│   ├── api/routes/demo.py          ← def vs async def vs blocking demo                 [NEW]
│   └── cli.py                      ← asyncio.run(...)                                  [CHANGED]
├── alembic/env.py                  ← async migrations (run_sync)                       [CHANGED]
├── scripts/concurrency_demo.py     ← timing demo                                       [NEW]
└── tests/                          ← async tests, mocked HTTP + email                  [CHANGED]
```
No database schema change, so the migrations are the same as in Lesson 5.

## Key concepts

### 1. Async SQLAlchemy
```python
engine = create_async_engine("sqlite+aiosqlite:///./app.db")   # driver changed!
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
```
| Sync (Lesson 5) | Async (Lesson 6) |
|---|---|
| `db.get(Item, id)` | `await db.get(Item, id)` |
| `db.scalars(stmt)` | `await db.scalars(stmt)` |
| `db.commit()` / `db.refresh(x)` | `await db.commit()` / `await db.refresh(x)` |
| `db.delete(x)` | `await db.delete(x)` |
| `db.add(x)` | `db.add(x)` (**no await**, it only stages the object) |

Drivers: SQLite uses **aiosqlite**, PostgreSQL uses **asyncpg** (`postgresql+asyncpg://…`).

### 2. Two async traps (and how we avoid them)
* **`expire_on_commit=False`**: otherwise reading `item.name` after a commit would run a
  hidden query, which **crashes** in async (`MissingGreenlet` error).
* **`lazy="raise"` on relationships**: reading `item.owner` without loading it first
  raises a clear error instead of a hidden query. Load it explicitly when you need it:
  `select(Item).options(selectinload(Item.owner))`. (Tested in `test_lazy_raise_…`.)
* **One session = one connection**: never run two queries on the **same** session with
  `asyncio.gather`. Run them one after another.

### 3. Lifespan: startup and shutdown
```python
@asynccontextmanager
async def lifespan(app):
    app.state.http_client = httpx.AsyncClient(timeout=5)   # startup
    yield                                                   # app runs
    await app.state.http_client.aclose()                    # shutdown
    await engine.dispose()

app = FastAPI(lifespan=lifespan)
```
Use it for **expensive shared things**: HTTP clients, DB pools, ML models, caches.
It replaces the old, deprecated `@app.on_event("startup")`.

### 4. Calling other APIs with httpx
```python
r = await self.client.get(f"{self.base_url}/latest", params={"from": "USD", "to": "EUR"})
```
Rules for production:
1. **One shared `AsyncClient`**, created in lifespan. It reuses connections and is much faster.
2. **Always set a timeout.** A slow partner API must never freeze yours.
3. **Turn network errors into your own errors** and map them to the right status code:
   * the partner API failed → **502 Bad Gateway**
   * the partner API was too slow → **504 Gateway Timeout**
4. Make independent calls **at the same time** with `asyncio.gather`:
```python
rates = await asyncio.gather(*(self.get_rate("USD", c) for c in ["EUR", "INR", "GBP"]))
# 3 calls × 0.3 s → ~0.3 s total, not 0.9 s   (tested in test_gather_runs_…)
```

### 5. BackgroundTasks
```python
async def register(payload, users, background_tasks: BackgroundTasks, email: EmailSenderDep):
    user = await users.create(payload)
    background_tasks.add_task(email.send, user.email, "Welcome!", "...")
    return user          # the response is sent NOW, and the email is sent AFTER it
```
* Good for **short, non-critical** jobs: emails, logs, cache refresh.
* Pass **plain values** (`user.email`), not the DB session or ORM objects, because the request's
  session may be closed by the time the task runs.
* ⚠️ If the server restarts, the task is **lost**. For important or long jobs (payments,
  video processing, retries) use a **job queue** (Celery, ARQ, Dramatiq + Redis).

### 6. Reusable constrained types
```python
CurrencyCode = Annotated[str, StringConstraints(to_upper=True, pattern=r"^[A-Za-z]{3}$")]
currencies: Annotated[list[CurrencyCode], Query(min_length=1, max_length=5)]
```
🐛 **Found by a failing test:** Pydantic checks `pattern` **before** `to_upper`, so
`^[A-Z]{3}$` rejected `"eur"`. The fix was a pattern that accepts both cases.

### 7. Async testing
* Tests are `async def`, run by the **AnyIO** pytest plugin (installed with FastAPI).
* `httpx.AsyncClient(transport=ASGITransport(app=app))` calls the app in memory.
* **Never call the real internet in tests.** `httpx.MockTransport` fakes the
  exchange-rate API, including errors and timeouts (`test_prices.py`).
* The email sender is replaced by `FakeEmailSender` with an `outbox` list.
* `with TestClient(app):` runs the lifespan, so we test startup and shutdown too.

## Run it
```powershell
cd C:\Users\hp\Desktop\FastAPI\lesson_06_async
..\.venv\Scripts\Activate.ps1
pip install -r ..\requirements.txt      # new: aiosqlite
alembic upgrade head
fastapi dev app/main.py                 # http://127.0.0.1:8000/docs
python scripts/concurrency_demo.py      # (second terminal) see async in action
pytest -v                               # 41 tests
```
In `/docs`: register, then a **"Welcome!" email** line appears in the server log about 1 s after
the response. Create an item and call `/items/{id}/prices` with `EUR` and `INR`. These are real exchange rates.

## Key notes to remember
* Use `async def` only if everything inside it is non-blocking (`await`). Otherwise use `def`.
* **Never** put `time.sleep`, `requests`, sync DB calls or heavy CPU work directly in `async def`.
* Wrap unavoidable blocking calls with `anyio.to_thread.run_sync`.
* Async SQLAlchemy needs `expire_on_commit=False`. Use `lazy="raise"` and load relationships explicitly.
* Create one shared httpx client in lifespan, **always with a timeout**, and return 502/504 on failure.
* Use `asyncio.gather` for independent calls, but never on the same DB session.
* BackgroundTasks suit small jobs. Use a real job queue for important ones.
* Tests mock every external service.

## Practice tasks
1. Add `GET /items/{id}/with-owner` that loads the owner with
   `selectinload(Item.owner)` and returns the owner's email (it must not raise).
2. Add a simple **cache** for exchange rates in `app.state` (a dict with expiry time)
   so the same currency isn't fetched more than once a minute. Test it with `rates_handler.calls`.
3. Make `ExchangeRateService.get_rate` **retry once** on timeout before giving up.
4. Add a background task that logs "item created" with the item id and owner email.

**Next — Lesson 7:** Error handling and observability: global exception handlers, a
consistent error format, structured (JSON) logging, request-ID middleware, CORS,
and timing middleware.
