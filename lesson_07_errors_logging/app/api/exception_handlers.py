"""
GLOBAL exception handlers - every error leaves the API in the SAME format.

Handled here:
  AppError                -> our domain errors (404, 409, 401, 403, 502, 504...)
  HTTPException           -> errors raised by FastAPI/Starlette or old code
                             (unknown URL 404, 405, OAuth2 "Not authenticated"...)
  RequestValidationError  -> bad input (422) - WITHOUT echoing the input back
  Exception               -> any bug (500) - logged with stack trace, nothing leaked
"""
import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import AppError
from app.core.logging import request_id_var
from app.core.middleware import REQUEST_ID_HEADER

logger = logging.getLogger("app.errors")

# Nicer codes for common HTTP statuses (others are derived from the phrase)
_STATUS_CODES = {
    401: "not_authenticated",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    422: "validation_error",
    429: "rate_limited",
}


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None) or request_id_var.get()


def _error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    request_id = _request_id(request)
    body = {"error": {"code": code, "message": message, "details": details, "request_id": request_id}}
    all_headers = dict(headers or {})
    if request_id:
        all_headers[REQUEST_ID_HEADER] = request_id
    # int(): AppError uses HTTPStatus enums -> send a plain number
    return JSONResponse(status_code=int(status_code), content=body, headers=all_headers)


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    # Expected errors are not bugs -> log at INFO/WARNING, no stack trace
    log = logger.warning if exc.status_code >= 500 else logger.info
    log("%s: %s", exc.code, exc.message, extra={"error_code": exc.code, "status": int(exc.status_code)})
    return _error_response(request, exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    status_code = exc.status_code
    code = _STATUS_CODES.get(status_code) or HTTPStatus(status_code).phrase.lower().replace(" ", "_")
    if isinstance(exc.detail, str):
        message, details = exc.detail, None
    else:
        message, details = HTTPStatus(status_code).phrase, exc.detail
    return _error_response(request, status_code, code, message, details, getattr(exc, "headers", None))


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI's default 422 body includes the "input" the client sent.
    # That can contain PASSWORDS -> we return only field + message + type.
    details = [
        {
            "field": ".".join(str(part) for part in err["loc"]),
            "message": err["msg"],
            "type": err["type"],
        }
        for err in exc.errors()
    ]
    return _error_response(request, 422, "validation_error", "Request validation failed", details)


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Called by RequestContextMiddleware (main path) and registered for `Exception`
    as a fallback for errors outside our middleware.
    """
    # A BUG. Log everything (with stack trace) for developers...
    # (set the request id explicitly: in the fallback path our middleware has
    # already finished and reset the ContextVar)
    token = request_id_var.set(_request_id(request))
    try:
        logger.error(
            "Unhandled error on %s %s", request.method, request.url.path,
            exc_info=(type(exc), exc, exc.__traceback__),
        )
    finally:
        request_id_var.reset(token)
    # ...but tell the client NOTHING internal (no stack trace, no exception text:
    # it may contain SQL, file paths, passwords).
    return _error_response(request, 500, "internal_error", "Internal server error")


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
