from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class ItemBase(BaseModel):
    name: str = Field(min_length=1, max_length=100, examples=["Laptop"])
    price: float = Field(gt=0, le=99_999_999)
    in_stock: bool = True


class ItemCreate(ItemBase):
    pass


class ItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    price: float | None = Field(default=None, gt=0, le=99_999_999)
    in_stock: bool | None = None


class ItemRead(ItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int | None
    created_at: datetime
    updated_at: datetime


# NEW in Lesson 6
# A reusable constrained type: 3 letters, auto upper-cased ("eur" -> "EUR").
# NOTE: Pydantic checks `pattern` BEFORE `to_upper`, so the pattern must
# accept lower-case too (we found this with a failing test!).
CurrencyCode = Annotated[str, StringConstraints(to_upper=True, pattern=r"^[A-Za-z]{3}$")]


class ItemPrices(BaseModel):
    item_id: int
    base_currency: str
    price: float
    converted: dict[str, float]
