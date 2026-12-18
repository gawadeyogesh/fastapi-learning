"""
MIDDLEWARE = code that runs for EVERY request, before and after the route.

    request  ──▶ [CORS] ──▶ [RequestContext] ──▶ route
    response ◀── [CORS] ◀── [RequestContext] ◀── route

RequestContextMiddleware does 5 jobs:
  1. Request ID   - reuse the client's X-Request-ID (if safe) or create one,
                    return it in the response header, put it in every log line.
  2. Timing       - measure how long the request took (Server-Timing header).
  3. Access log   - one structured log line per request.
  4. Security headers - small, safe defaults for every response.
  5. Safety net   - turn ANY unhandled exception into our JSON 500 response.

Why catch errors HERE (job 5) and not only with app.add_exception_handler(Exception)?
Starlette sends `Exception` handlers to its OUTERMOST layer (ServerErrorMiddleware),
which runs OUTSIDE this middleware. That works, but:
  * the 500 response would miss X-Request-ID, Server-Timing and security headers,
  * Starlette re-raises the error afterwards, so uvicorn logs the stack trace a
    SECOND time ("Exception in ASGI application").
Catching here gives one clean log entry and a complete response.
"""
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import request_id_var

REQUEST_ID_HEADER = "X-Request-ID"
# Only accept "safe" ids from clients -> stops log injection (newlines, huge strings)
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",   # browser must not guess content types
    "X-Frame-Options": "DENY",             # page can't be put in an <iframe> (clickjacking)
    "Referrer-Policy": "no-referrer",
}

access_logger = logging.getLogger("app.access")

UnhandledErrorHandler = Callable[[Request, Exception], Awaitable[Response]]


class RequestContextMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, on_unhandled_error: UnhandledErrorHandler) -> None:
        super().__init__(app)
        # The 500 handler is PASSED IN (not imported) -> no circular import
        self.on_unhandled_error = on_unhandled_error

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get(REQUEST_ID_HEADER)
        request_id = incoming if incoming and _VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex

        request.state.request_id = request_id      # for exception handlers
        token = request_id_var.set(request_id)     # for every log line
        start = time.perf_counter()
        status_code = 500                          # if the route crashes
        try:
            try:
                response = await call_next(request)
            except Exception as exc:          # a bug somewhere inside the app
                response = await self.on_unhandled_error(request, exc)
            status_code = response.status_code
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 1)
            level = logging.ERROR if status_code >= 500 else logging.WARNING if status_code >= 400 else logging.INFO
            access_logger.log(
                level,
                "%s %s -> %s (%.1f ms)",
                request.method, request.url.path, status_code, duration_ms,
                extra={   # request_id is added automatically (see core/logging.py)
                    "method": request.method,
                    "path": request.url.path,
                    "status": status_code,
                    "duration_ms": duration_ms,
                    "client_ip": request.client.host if request.client else None,
                },
            )
            request_id_var.reset(token)

        response.headers[REQUEST_ID_HEADER] = request_id
        # Standard header: browsers show it in DevTools -> Network -> Timing
        response.headers["Server-Timing"] = f"app;dur={duration_ms}"
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response
