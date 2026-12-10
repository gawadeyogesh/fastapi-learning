"""
Testing a RACE CONDITION without real concurrency.

The real situation: two requests register "same@example.com" at the same moment.
  request A: get_by_email -> None          request B: get_by_email -> None
  request A: INSERT -> OK                  request B: INSERT -> UNIQUE violation!
Both passed the Python check; only the DATABASE constraint stops B.

We can't reliably make two requests collide, so we SIMULATE B: make the Python
check "miss" the existing user (monkeypatch), and check the DB-level safety net.
"""
import pytest

from app.schemas.user import UserCreate
from app.services.user_service import EmailAlreadyRegisteredError, UserService
from tests.factories import create_user, user_data


async def test_unique_violation_becomes_409_error_not_500(db_session, monkeypatch):
    await create_user(db_session, email="race@example.com")
    service = UserService(db_session)

    async def check_missed_the_other_request(email):
        return None                       # pretend the other request hasn't committed yet

    monkeypatch.setattr(service, "get_by_email", check_missed_the_other_request)

    with pytest.raises(EmailAlreadyRegisteredError):
        await service.create(UserCreate(**user_data(email="race@example.com")))


async def test_session_still_usable_after_the_failed_insert(db_session, monkeypatch):
    """The service must ROLLBACK after IntegrityError, or the session is broken."""
    await create_user(db_session, email="race2@example.com")
    service = UserService(db_session)

    async def missed(email):
        return None

    monkeypatch.setattr(service, "get_by_email", missed)
    with pytest.raises(EmailAlreadyRegisteredError):
        await service.create(UserCreate(**user_data(email="race2@example.com")))

    monkeypatch.undo()
    other = await create_user(db_session, email="after-race@example.com")
    assert other.id is not None
