"""
Reusable response shapes shared by every feature.
"""
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """
    GENERIC paginated response:  Page[ItemRead], Page[UserRead], ...
    Production APIs return metadata (total) so the frontend can draw
    "Page 2 of 7" without a second request.
    """
    items: list[T]
    total: int
    skip: int
    limit: int
