"""
Application (domain) errors.

IDEA: services raise meaningful errors (ItemNotFoundError, EmailAlreadyRegisteredError...).
ONE global handler (app/api/exception_handlers.py) turns ANY AppError into the
same JSON error format. Routes no longer need try/except blocks.

Each error class knows:
  status_code -> which HTTP status to return
  code        -> a stable, machine-readable string the FRONTEND can rely on
                 (messages may change or be translated; codes never change)
  message     -> human-readable text

No FastAPI import here -> services stay framework-free.
"""
from http import HTTPStatus
from typing import Any


class AppError(Exception):
    status_code: int = HTTPStatus.INTERNAL_SERVER_ERROR
    code: str = "app_error"
    message: str = "Application error"
    headers: dict[str, str] | None = None

    def __init__(
        self,
        message: str | None = None,
        *,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.message = message or self.message
        self.details = details
        if headers is not None:
            self.headers = headers
        super().__init__(self.message)


# ---------------- generic categories ----------------
class NotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "not_found"
    message = "Resource not found"


class ConflictError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "conflict"
    message = "Resource already exists"


class AuthenticationError(AppError):
    status_code = HTTPStatus.UNAUTHORIZED
    code = "not_authenticated"
    message = "Could not validate credentials"
    headers = {"WWW-Authenticate": "Bearer"}   # required by the HTTP spec for 401


class PermissionDeniedError(AppError):
    status_code = HTTPStatus.FORBIDDEN
    code = "permission_denied"
    message = "You do not have permission to do this"


class UpstreamError(AppError):
    """A service WE call failed (another API)."""
    status_code = HTTPStatus.BAD_GATEWAY
    code = "upstream_error"
    message = "An external service failed"


class UpstreamTimeoutError(UpstreamError):
    status_code = HTTPStatus.GATEWAY_TIMEOUT
    code = "upstream_timeout"
    message = "An external service did not answer in time"
