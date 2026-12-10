"""
The ONE error format used by every endpoint:

{
  "error": {
    "code": "item_not_found",            <- stable, for code (frontend `if`s)
    "message": "Item 42 not found",      <- for humans
    "details": {"item_id": 42},          <- optional extra info
    "request_id": "3f2a9c..."            <- give this to support / search the logs
  }
}
"""
from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


def error_responses(*status_codes: int) -> dict[int | str, dict[str, Any]]:
    """Document error responses in OpenAPI (/docs):  responses=error_responses(404, 403)"""
    return {code: {"model": ErrorResponse} for code in status_codes}
