"""
Schemas = the shape of data going IN and OUT of the API (Pydantic models).
Moved out of main.py so every router/service can import them.
"""
from pydantic import BaseModel, Field


class ItemBase(BaseModel):
    """Fields shared by create & read -> no duplication."""
    name: str = Field(min_length=1, max_length=100, examples=["Laptop"])
    price: float = Field(gt=0)
    in_stock: bool = True


class ItemCreate(ItemBase):
    pass


class ItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    price: float | None = Field(default=None, gt=0)
    in_stock: bool | None = None


class ItemRead(ItemBase):
    id: int
