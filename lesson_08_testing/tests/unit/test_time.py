"""
MOCKING TIME with time-machine.

Never write  `time.sleep(5 * 60)`  to test that a token expires after 5 minutes.
Instead we "travel" in time: the code under test sees a fake clock.
"""
from datetime import datetime, timedelta, timezone

import pytest
import time_machine

from app.core.config import Settings
from app.core.security import InvalidTokenError, create_access_token, decode_access_token

S = Settings(
    jwt_secret_key="unit-test-secret-key-long-enough-for-hs256-0123456789",
    access_token_expire_minutes=5,
    _env_file=None,
)
START = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


def test_token_valid_until_expiry_then_rejected():
    with time_machine.travel(START, tick=False) as clock:      # tick=False: clock is FROZEN
        token = create_access_token(1, S)

        clock.shift(timedelta(minutes=4, seconds=59))
        assert decode_access_token(token, S)["sub"] == "1"     # still valid

        clock.shift(timedelta(seconds=2))                      # now 5:01 later
        with pytest.raises(InvalidTokenError, match="expired"):
            decode_access_token(token, S)


def test_token_contains_issue_and_expiry_times():
    with time_machine.travel(START, tick=False):
        payload = decode_access_token(create_access_token(1, S), S)
    assert payload["iat"] == int(START.timestamp())
    assert payload["exp"] == int((START + timedelta(minutes=5)).timestamp())


def test_token_from_the_future_is_rejected():
    """A token whose 'iat' is in the future (clock skew / forged) is refused."""
    with time_machine.travel(START + timedelta(hours=1), tick=False):
        token = create_access_token(1, S)
    with time_machine.travel(START, tick=False):
        with pytest.raises(InvalidTokenError):
            decode_access_token(token, S)
