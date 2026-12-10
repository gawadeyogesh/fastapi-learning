"""Time travel at the API level: log in, jump 6 minutes ahead, token is dead."""
from datetime import datetime, timedelta, timezone

import time_machine

from tests.conftest import API, PASSWORD


async def test_logged_in_user_is_logged_out_after_expiry(client):
    await client.post(f"{API}/auth/register", json={"email": "t@example.com", "password": PASSWORD})

    with time_machine.travel(datetime(2030, 1, 1, tzinfo=timezone.utc), tick=False) as clock:
        r = await client.post(f"{API}/auth/login", data={"username": "t@example.com", "password": PASSWORD})
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        assert (await client.get(f"{API}/users/me", headers=headers)).status_code == 200

        clock.shift(timedelta(minutes=6))          # test settings: tokens live 5 minutes
        r = await client.get(f"{API}/users/me", headers=headers)
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "not_authenticated"
