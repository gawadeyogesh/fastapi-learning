"""Integration tests: UserService + real database, using factories."""
import pytest

from app.services.user_service import EmailAlreadyRegisteredError, UserService
from tests.factories import DEFAULT_PASSWORD, create_user, user_data


async def test_email_is_normalised(db_session):
    user = await create_user(db_session, email="MiXeD@Example.COM")
    assert user.email == "mixed@example.com"
    assert await UserService(db_session).get_by_email("MIXED@example.com") is not None


async def test_duplicate_email_in_any_case(db_session):
    await create_user(db_session, email="dup@example.com")
    from app.schemas.user import UserCreate
    with pytest.raises(EmailAlreadyRegisteredError):
        await UserService(db_session).create(UserCreate(**user_data(email="DUP@example.com")))


@pytest.mark.parametrize(
    ("email", "password", "ok"),
    [
        ("auth@example.com", DEFAULT_PASSWORD, True),
        ("AUTH@example.com", DEFAULT_PASSWORD, True),       # email case doesn't matter
        ("auth@example.com", DEFAULT_PASSWORD.lower(), False),  # password case DOES matter
        ("auth@example.com", "", False),
        ("nobody@example.com", DEFAULT_PASSWORD, False),
    ],
    ids=["correct", "email-upper-case", "password-wrong-case", "empty-password", "unknown-email"],
)
async def test_authenticate(db_session, email, password, ok):
    await create_user(db_session, email="auth@example.com")
    result = await UserService(db_session).authenticate(email, password)
    assert (result is not None) == ok


async def test_list_is_ordered_by_id(db_session):
    users = [await create_user(db_session) for _ in range(3)]
    listed = await UserService(db_session).list()
    assert [u.id for u in listed] == [u.id for u in users]


async def test_every_test_starts_with_an_empty_database(db_session):
    """Proves the rollback-per-test fixture: nothing from other tests is visible."""
    assert await UserService(db_session).list() == []
