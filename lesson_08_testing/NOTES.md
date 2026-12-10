# Lesson 8 — Testing Like a Pro

We already had tests since Lesson 1. Lesson 8 turns them into a **professional test suite**.
The app is the same as Lesson 7, plus **one real bug fix found by the new tests**.

| Before (Lesson 7) | Now (Lesson 8) |
|---|---|
| 12 test files in one folder | **Test pyramid**: `unit/`, `integration/`, `api/` + markers |
| Tables created and dropped for every test | Tables created **once**, each test **rolled back** (faster) |
| Copy-pasted test data | **Factories**: `create_user(db, is_superuser=True)` |
| Only SQLite | SQLite **and real PostgreSQL** (Docker) |
| Waiting for time to pass | **Time travel** with `time-machine` |
| A few hand-picked examples | **Property-based** tests (Hypothesis) and `parametrize` tables |
| "I think it's tested" | **Coverage report**, which fails under 90% |
| Run tests by hand | **CI**: GitHub runs everything on every push |
| — | **Contract tests** on the OpenAPI schema |
| 69 tests | **104 tests on SQLite, 105 on PostgreSQL, 97% coverage** |

## 1. The test pyramid

```
            /\        api/          few, slow-ish  - full HTTP: URL, auth, JSON, status codes
           /  \
          /----\      integration/  more           - services + a REAL database
         /      \
        /--------\    unit/         many, fastest  - pure logic: no DB, no HTTP
```
* **Unit**: `security.py`, `SortParams`, the log formatter, property tests. Milliseconds each.
* **Integration**: services with a real database. They catch SQL, constraint and transaction bugs.
* **API**: the whole stack, as a client sees it.

The folder name becomes a **marker** automatically (`conftest.py`):
```powershell
pytest -m unit                 # only fast unit tests (while coding)
pytest -m "not slow"           # skip the timing demos
pytest -m "integration or api"
pytest -k authenticate         # by name
```
`--strict-markers` (in `pytest.ini`): a typo like `@pytest.mark.slwo` is an **error**, not silently ignored.

## 2. Fast, isolated database tests: rollback per test

```
session start:  CREATE all tables (once)
each test:      BEGIN ─▶ test runs (app "commits" = SAVEPOINTs) ─▶ ROLLBACK
session end:    DROP all tables
```
```python
async with db_engine.connect() as connection:
    outer = await connection.begin()
    session = AsyncSession(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    await outer.rollback()           # everything the test wrote disappears
```
* Every test starts with an **empty database** (tested in `test_every_test_starts_with_an_empty_database`).
* It's much faster than creating tables for every test, especially on PostgreSQL.
* SQLite needs a small official recipe (the `connect` and `begin` events) for SAVEPOINTs to work.

**Fast password hashing in tests:** Argon2 is slow on purpose. Tests swap in Argon2 with the
**lowest cost settings**. It's the same algorithm and the same code, just cheap.

## 3. Factories (`tests/factories.py`)
```python
user  = await create_user(db)                          # any valid, UNIQUE user
admin = await create_user(db, is_superuser=True)       # mention only what matters
item  = await create_item(db, owner=user, price=5)
body  = user_data(email="x@example.com")               # dict for API requests
```
* A counter makes every email and name **unique**, so tests never collide.
* Factories go **through the services**, so they follow the app's rules (hashing, lower-case email).
* When you add a field, you update **one** file instead of 50 tests.

## 4. Testing on the real database (PostgreSQL in Docker)
```powershell
docker compose -f docker-compose.test.yml up -d --wait
$env:TEST_DATABASE_URL="postgresql+asyncpg://test:test@localhost:5433/test"
pytest                                         # header shows: test database: postgresql+asyncpg://...
docker compose -f docker-compose.test.yml down
Remove-Item Env:TEST_DATABASE_URL
```
**Why bother? SQLite and PostgreSQL behave differently:**

| Rule | SQLite | PostgreSQL |
|---|---|---|
| `String(100)` length | ❌ **ignored**, stores 101+ characters | ✅ error |
| Foreign keys | ❌ **off by default** | ✅ always on |
| Types, time zones, locking | relaxed | strict |

### 🐛 Real bug found: SQLite didn't check foreign keys
`test_foreign_key_rejects_unknown_owner` **failed on SQLite**: an item with `owner_id=999999`
(no such user) was saved, and `ondelete="SET NULL"` did nothing.
**Fix in the app** (`app/db/session.py`): run `PRAGMA foreign_keys=ON` on every SQLite connection.
Tests that must use PostgreSQL are marked and skipped with a reason on SQLite:
```python
@pytest.mark.postgres_only
@pytest.mark.skipif(IS_SQLITE, reason="SQLite ignores VARCHAR length ...")
```

## 5. Time travel (`time-machine`)
```python
with time_machine.travel(START, tick=False) as clock:   # frozen clock
    token = create_access_token(1, settings)            # expires in 5 minutes
    clock.shift(timedelta(minutes=4, seconds=59)); decode_access_token(token, settings)  # still valid
    clock.shift(timedelta(seconds=2))                     # expired
```
❌ Never `time.sleep(300)` in a test. Also tested at API level: log in, jump 6 minutes ahead, get 401.

## 6. Table tests: `@pytest.mark.parametrize`
```python
@pytest.mark.parametrize(("email", "password", "ok"), [
    ("auth@example.com", PASSWORD, True),
    ("AUTH@example.com", PASSWORD, True),           # email case doesn't matter
    ("auth@example.com", PASSWORD.lower(), False),  # password case DOES
], ids=["correct", "email-upper-case", "password-wrong-case"])
```
One test function covers many cases, each with a readable name in the report.

🐛 **Found while building this:** async tests and `parametrize` broke
(`'SubRequest' object has no attribute 'param'`). Our hook that adds the `anyio` marker ran
**after** AnyIO's own hook. The fix is `@pytest.hookimpl(tryfirst=True)`. We found it with a minimal
two-test reproduction.

## 7. Property-based tests (Hypothesis)
```python
@given(value=st.text())
def test_sort_never_crashes_and_never_allows_unknown_fields(value):
    try:
        field, _ = sorter(value)
    except HTTPException as e:
        assert e.status_code == 422          # clean error...
    else:
        assert field in ALLOWED              # ...or a whitelisted field. Never a 500.
```
Instead of 3 examples you choose, Hypothesis tries **hundreds** of inputs, including empty strings,
unicode, `"-"` and `"--"`. When it finds a failure, it **shrinks** it to the simplest failing input.
It's great for validators, parsers and anything that takes user input.

## 8. Mocking: replace only what you don't control
| Thing | Replaced with | Why |
|---|---|---|
| Exchange-rate API | `httpx.MockTransport` | No internet, and we can simulate 500 and timeout |
| Email provider | `FakeEmailSender` (outbox list) | Nothing is really sent |
| `asyncio.sleep` in the email sender | `monkeypatch` | The test doesn't wait 1 s |
| CLI's database | `monkeypatch` the test session | The CLI is tested on the test DB |
| A concurrent request (race) | `monkeypatch` `get_by_email` → `None` | We simulate the collision |

❌ Don't mock your **own** database or services in integration tests. Then you'd only be testing the mocks.

### Testing a race condition (`test_race_conditions.py`)
Two requests register the same email at the same time, and **both** pass the Python check.
Only the database's UNIQUE constraint stops the second one. We simulate request B by making the
check "miss", then confirm that the result is a clean **409** (not a 500) and the session still works.

## 9. Coverage
```powershell
pytest --cov                          # table in the terminal, fails under 90%
pytest --cov --cov-report=html        # open htmlcov/index.html: every line in red or green
```
* `branch = true` checks that **both sides** of every `if` were tested.
* 🐛 **Gotcha found:** lines after `await db...` showed as **missing although they ran**.
  Async SQLAlchemy uses **greenlets**, so the fix is `concurrency = greenlet,thread` in `.coveragerc`.
* Coverage showed **real** gaps. We then added tests for the race condition, "database down" → 503,
  the CLI tool and the real email sender. Coverage went from 92% to **97%**.
* 💡 Coverage shows what is **not** tested. 100% doesn't mean bug-free. Aim for high coverage of **important** code;
  don't write useless tests just to reach 100%.

## 10. Contract tests on `/openapi.json` (`test_openapi.py`)
* **The route list is fixed.** Removing or renaming an endpoint by accident fails the test.
* **The error format is documented** for 404 responses.
* **No response schema contains a `password` field.** It follows nested schemas too, such as `Page[ItemRead]` → `ItemRead`.
* Every endpoint has a tag and a summary.

## 11. CI: GitHub Actions (`.github/workflows/tests.yml` in the repo root)
On every push or pull request, GitHub runs the Lesson 8 suite **twice**: on SQLite and on a
PostgreSQL service container. Results appear in the repo's **Actions** tab, and a ✅ or ❌ shows next to every commit.
Before pushing, we **simulated CI locally**: a clean copy without `.env` and an empty `TEST_DATABASE_URL`.

## Run it
```powershell
cd C:\Users\hp\Desktop\FastAPI
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt         # NEW: dev tools are in their own file
cd lesson_08_testing
pytest                                       # SQLite: 104 passed, 1 skipped
pytest -m unit                               # fastest feedback while coding
pytest --cov                                 # coverage
# PostgreSQL: see section 4
```

## Key notes to remember
* Pyramid: many unit tests, some integration, fewer API tests. Folders plus markers.
* Use one database per session and **roll back after each test**: fast and isolated.
* Use factories, not copy-pasted data.
* **Test on the database you use in production.** SQLite hides bugs (foreign keys, lengths).
* Mock only external things (HTTP, email, time), never your own DB in integration tests.
* Travel in time instead of sleeping.
* Use parametrize for tables of cases and Hypothesis for "any input" rules.
* Use coverage to **find** untested paths, not as a goal by itself.
* Contract tests protect your clients, and CI runs everything on every push.
* When a tool acts strangely, make a **minimal reproduction** first (we did twice).

## Practice tasks
1. Add a test that runs **two registrations truly concurrently** with `asyncio.gather` on PostgreSQL
   (two separate sessions), and check that exactly one gets 201 and the other 409.
2. Write a Hypothesis test for `ItemCreate`: any `price` > 0 and ≤ 99,999,999 is accepted, anything else gives a `ValidationError`.
3. Add `pytest-xdist` and run `pytest -n auto`. What breaks with the session-scoped database, and how would you fix it?
4. Add a CI step that uploads `htmlcov/` as a build artifact.

**Next — Lesson 9:** Deployment: Dockerfile (multi-stage), docker-compose with PostgreSQL,
Gunicorn/Uvicorn workers, migrations on deploy, health checks, environment config and secrets.
