"""
ORM MODEL = a Python class that maps to a DATABASE TABLE.

Don't mix this up with schemas:
  models/item.py   -> how data is STORED   (SQLAlchemy, table "items")
  schemas/item.py  -> how data is SENT/RECEIVED over the API (Pydantic)
"""
from sqlalchemy import Boolean, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Item(TimestampMixin, Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    # Numeric (not Float) for money -> no 0.1 + 0.2 = 0.30000000000000004 problems
    price: Mapped[float] = mapped_column(Numeric(10, 2))
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True)

    def __repr__(self) -> str:
        return f"<Item id={self.id} name={self.name!r}>"
