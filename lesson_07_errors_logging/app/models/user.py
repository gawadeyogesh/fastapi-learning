from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.item import Item


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))   # NEVER the plain password
    full_name: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False)

    # One user -> many items
    # lazy="raise": reading user.items without loading it first raises an error
    # instead of running a hidden query (hidden queries CRASH in async code).
    # Load explicitly with selectinload() when you need it.
    items: Mapped[list["Item"]] = relationship(back_populates="owner", lazy="raise")

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email!r}>"
