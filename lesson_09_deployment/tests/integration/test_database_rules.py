"""
Rules that the DATABASE enforces (not Python).
These are the tests where SQLite and PostgreSQL can behave DIFFERENTLY -
the reason to run the suite against the real production database too.
"""
import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models.item import Item
from app.models.user import User
from tests.conftest import IS_SQLITE
from tests.factories import create_item, create_user


async def test_unique_email_enforced_by_database(db_session):
    """Even if Python checks were skipped, the UNIQUE constraint stops duplicates."""
    db_session.add(User(email="same@example.com", hashed_password="x"))
    await db_session.commit()
    db_session.add(User(email="same@example.com", hashed_password="y"))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_deleting_user_keeps_items_with_owner_set_to_null(db_session):
    """
    items.owner_id has  ForeignKey(..., ondelete="SET NULL").
    Deleting a user must keep their items and clear owner_id.
    """
    user = await create_user(db_session)
    item = await create_item(db_session, owner=user)

    await db_session.delete(user)
    await db_session.commit()

    await db_session.refresh(item)
    assert item.owner_id is None


async def test_foreign_key_rejects_unknown_owner(db_session):
    db_session.add(Item(name="Ghost", price=1, owner_id=999_999))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.postgres_only
@pytest.mark.skipif(IS_SQLITE, reason="SQLite ignores VARCHAR length - run with TEST_DATABASE_URL=postgresql+asyncpg://...")
async def test_varchar_length_enforced(db_session):
    """
    Item.name is String(100). Pydantic normally stops long names before the DB,
    but if some code skips validation, PostgreSQL still refuses.
    SQLite would silently store 101 characters!
    """
    db_session.add(Item(name="x" * 101, price=1))
    with pytest.raises(DBAPIError):
        await db_session.commit()
    await db_session.rollback()
