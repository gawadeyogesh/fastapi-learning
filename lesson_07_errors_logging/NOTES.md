# Lesson 7 — Error Handling & Observability (Logging, Request IDs, Middleware, CORS)

Up to Lesson 6, every route had its own `try / except → HTTPException`, errors had
different shapes (`{"detail": "..."}`, lists, plain text), and logs were plain `print`-style
lines. When something broke in production you couldn't answer:
*"What happened to **this user's** request at 10:42?"*

Lesson 7 makes the API **production-observable**:

| Added | Gives you |
|---|---|
| **One error format** | The frontend handles every error the same way, using stable `code` strings |
| **Global exception handlers** | No more `try/except` in routes, and bugs never leak secrets |
| **Request ID** for every request | One ID links the response, every log line and the bug report |
| **Structured JSON logs** | Search and filter logs by any field (`status=500`, `request_id=…`) |
| **Middleware** | Timing, access log and security headers on every request |
| **CORS** | Browser apps (React, Vue…) on allowed sites can call the API |

## The one error format

```json
{
  "error": {
    "code": "item_not_found",          ← stable: the frontend writes  if (code === "item_not_found")
    "message": "Item 42 not found",    ← for humans (can change or be translated)
    "details": {"item_id": 42},        ← optional extra info (e.g. which fields are invalid)
    "request_id": "3f2a9c…"            ← give this to support, then search the logs for it
  }
}
```
| Situation | Status | `code` |
|---|---|---|
| Item doesn't exist | 404 | `item_not_found` |
| Unknown URL | 404 | `not_found` |
| Wrong HTTP method | 405 | `method_not_allowed` |
| Email already used | 409 | `email_already_registered` |
| No or bad token | 401 | `not_authenticated` (+ `WWW-Authenticate: Bearer`) |
| Not your item / not admin | 403 | `permission_denied` |
| Bad input | 422 | `validation_error` (+ list of fields) |
| Exchange-rate API failed / too slow | 502 / 504 | `exchange_rate_unavailable` / `exchange_rate_timeout` |
| **A bug** | 500 | `internal_error` (nothing else!) |

## What changed vs Lesson 6

```
lesson_07_errors_logging/
├── app/
│   ├── core/errors.py              ← AppError + NotFound/Conflict/Auth/Permission/Upstream  [NEW]
│   ├── core/logging.py             ← JSON/text logging, request_id on every record          [NEW]
│   ├── core/middleware.py          ← request ID, timing, access log, security headers       [NEW]
│   ├── api/exception_handlers.py   ← the 4 global handlers                                  [NEW]
│   ├── schemas/error.py            ← ErrorResponse model (shown in /docs)                   [NEW]
│   ├── main.py                     ← setup_logging, middleware, CORS, handlers              [CHANGED]
│   ├── core/config.py              ← LOG_LEVEL, LOG_JSON, CORS_ORIGINS                      [CHANGED]
│   ├── services/*.py               ← errors now inherit from AppError                       [CHANGED]
│   ├── api/deps.py, routes/*.py    ← try/except removed, AppErrors raised                   [CHANGED]
│   └── api/routes/demo.py          ← + /demo/crash (simulated bug)                          [CHANGED]
└── tests/ test_errors.py, test_middleware.py, test_logging.py                               [NEW]
```
⚠️ **API change for clients:** the error body changed from `{"detail": ...}` to `{"error": {...}}`.
In a real API this is a **breaking change**, so do it before launch or in `/api/v2`.

## Key concepts

### 1. Domain errors (`core/errors.py`)
```python
class AppError(Exception):
    status_code = 500; code = "app_error"; message = "Application error"

class NotFoundError(AppError):      status_code = 404; code = "not_found"
class ItemNotFoundError(NotFoundError): code = "item_not_found"     # in item_service.py
```
* Services raise errors that **mean something** (`ItemNotFoundError`), not HTTP errors.
* `core/errors.py` doesn't import FastAPI, so services stay framework-free.
* Routes have **no try/except**. Compare:
```python
# Lesson 6                                        # Lesson 7
try:                                              user = await users.create(payload)
    user = await users.create(payload)
except EmailAlreadyRegisteredError:
    raise HTTPException(409, "Email already…")
```

### 2. Four global exception handlers (`api/exception_handlers.py`)
| Handler | Catches | Notes |
|---|---|---|
| `app_error_handler` | our `AppError`s | Logged at INFO or WARNING; these are expected, not bugs |
| `http_exception_handler` | `HTTPException` (FastAPI, Starlette, old code) | Unknown URL, 405, OAuth2's "Not authenticated" |
| `validation_exception_handler` | bad input (422) | Returns field + message + type, but **never the input**. FastAPI's default 422 echoes the input, which can contain **passwords** (tested). |
| `unhandled_exception_handler` | any other `Exception` = **a bug** | Full stack trace **in the logs**, generic message **to the client** |

```
Client sees:   {"error": {"code": "internal_error", "message": "Internal server error", "request_id": "fedd59…"}}
Log contains:  {"level": "ERROR", "message": "Unhandled error on GET /api/v1/demo/crash",
                "request_id": "fedd59…", "exc_info": "Traceback… RuntimeError: DB connection failed: postgres://admin:SuperSecret@…"}
```
🔒 Exception text can contain SQL, file paths, passwords. **Never** send it to clients.

### 3. `DEBUG=true` shows stack traces to everyone
With `FastAPI(debug=True)`, Starlette **skips** your 500 handler and returns the full stack trace
as plain text. That's useful on your laptop and a **data leak in production**.
We found this when a test failed: the lesson `.env` had `DEBUG=true`. The fix in `conftest.py`
is to force `DEBUG=false`, because tests must never depend on a developer's `.env`.

### 4. Request ID: following one request everywhere
```
Client ──X-Request-ID: abc (optional)──▶ middleware
          • uses "abc" if it's safe (letters, digits, . _ -, max 64), else creates a new uuid
          • request_id_var.set(id)   ← ContextVar: separate value for every concurrent request
          • every log line during this request gets  request_id=…  automatically
Client ◀──X-Request-ID: abc── (also inside every error body)
```
* **Reuse** the incoming ID so a gateway, frontend and backend share **one** ID.
* **Check** it, so clients can't inject newlines or huge strings into your logs.
* It's added to **every** log record by a **log record factory**. Our first version used a
  `logging.Filter`, but that only works for **one** handler; a log shipper or pytest's
  capture would never see the ID.

### 5. Structured (JSON) logging
```
LOG_JSON=false (dev):  2026-12-10 23:16:50 WARNING [demo-req-001] app.access: GET /api/v1/items/12345 -> 404 (26.1 ms)
LOG_JSON=true (prod):  {"ts": "…", "level": "WARNING", "logger": "app.access", "message": "GET …",
                        "request_id": "demo-req-001", "method": "GET", "path": "/api/v1/items/12345",
                        "status": 404, "duration_ms": 26.1, "client_ip": "127.0.0.1"}
```
Log platforms (Datadog, ELK, Loki, CloudWatch) can search JSON fields: *all 500s in the last hour*, or
*every log line for request_id=…*. Add fields with `logger.info("…", extra={"order_id": 7})`.
Levels: **INFO** for normal events, **WARNING** for client errors (4xx), **ERROR** for server errors or bugs (5xx).

### 6. Middleware
```python
app.add_middleware(RequestContextMiddleware, on_unhandled_error=unhandled_exception_handler)
app.add_middleware(CORSMiddleware, ...)       # added LAST = OUTERMOST
```
```
request  → CORS → RequestContext → route
response ← CORS ← RequestContext ← route     (+ X-Request-ID, Server-Timing, security headers)
```
* **`Server-Timing: app;dur=4.1`** is a standard header, shown in browser DevTools → Network → Timing.
* **Security headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`. (Add `Strict-Transport-Security` once you serve HTTPS.)
* The middleware **also catches bugs** and returns the JSON 500 itself. That way the 500 response
  gets the request ID and the other headers, and the stack trace is logged **once** (Starlette's
  outer error layer would re-raise, so uvicorn would log it a second time).

### 7. CORS (Cross-Origin Resource Sharing)
A browser page on `http://localhost:3000` calling `http://localhost:8000` is **cross-origin**.
The browser first sends a *preflight* `OPTIONS` request, and the API must answer "yes, that site is allowed".
```python
CORSMiddleware(
    allow_origins=settings.cors_origins,   # EXACT list, from .env
    allow_credentials=False,               # Bearer tokens, not cookies
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID"],       # browser JS can read the request id
)
```
* ❌ Never use `allow_origins=["*"]` together with `allow_credentials=True`.
* CORS is a **browser** rule. It doesn't stop `curl` or other servers, so it is **not** authentication.

### 8. Errors in `/docs`
```python
router = APIRouter(prefix="/items", responses=error_responses(401, 403, 404, 422))
```
`/docs` now shows the `ErrorResponse` schema for these status codes, so frontend developers know the format.

## 🐛 Debugging story from this lesson
The tests passed, but a check on the **real** server showed `/demo/crash` **hanging**.
1. A minimal reproduction suggested a Starlette or uvicorn bug: the 500 headers arrived, the body never did.
2. **Wrong!** The real cause was **my test script**. It started the server with its output going to a
   **pipe** and read the pipe only at the end. A Windows pipe holds about 4 KB. A stack trace is bigger,
   so the server **blocked while writing its log**, which froze the event loop and left the response unfinished.
3. With output sent to a **file**, everything worked.

Lessons:
* **Always test on a real server too**, not only with in-memory test clients.
* **Make a minimal reproduction** before blaming a library, then **question your test setup**.
* In production, logs go to stdout and are read continuously by Docker or systemd, but a blocked log
  destination **can** freeze an async app. Logging is I/O too.

## Run it
```powershell
cd C:\Users\hp\Desktop\FastAPI\lesson_07_errors_logging
..\.venv\Scripts\Activate.ps1
alembic upgrade head
fastapi dev app/main.py              # text logs with [request_id]
pytest -v                            # 69 tests
```
Try these:
* `GET /api/v1/items/999`: see the error format and the `x-request-id` response header.
* `POST /api/v1/auth/register` with `{"email": "bad", "password": "x"}`: field errors, no echoed input.
* `GET /api/v1/demo/crash`: a generic 500 for the client and the full stack trace in the terminal.
  (With `DEBUG=true` in `.env` you'll see the debug stack trace instead. Set it to `false` to see production behaviour.)
* Set `LOG_JSON=true` in `.env` and restart to get JSON logs.

## Key notes to remember
* One error format everywhere: `{"error": {code, message, details, request_id}}`.
* Raise **domain errors** in services and let global handlers map them. No try/except in routes.
* Never send exception text or stack traces to clients, and never echo invalid input (passwords).
* `DEBUG=false` in production.
* Request ID on every request, in every log line and every error response.
* JSON logs in production, with useful `extra` fields. 4xx → WARNING, 5xx → ERROR.
* CORS: an exact list of origins. It's a browser rule, not security.
* Test on a real server too, and suspect your own test setup before blaming libraries.

## Practice tasks
1. Add a `RateLimitedError` (429, code `rate_limited`) and raise it from a simple
   in-memory limiter on `/auth/login` (for example max 5 attempts per minute per IP).
2. Log `user_id` on every access-log line when the request is authenticated
   (hint: set a second ContextVar in `get_current_user`).
3. Add `GZipMiddleware(minimum_size=1000)` and check that `Content-Encoding: gzip`
   appears for big list responses.
4. Make the frontend-facing `message` translatable: return `code` + `params` and
   build the English message from a dictionary.

**Next — Lesson 8:** Testing like a pro: test pyramid, factories and fixtures,
coverage reports, testing against PostgreSQL with Docker, and mocking time.
