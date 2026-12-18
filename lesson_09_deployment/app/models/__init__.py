# Import every model here so Alembic's autogenerate can "see" all tables.
from app.models.item import Item  # noqa: F401
from app.models.user import User  # noqa: F401
