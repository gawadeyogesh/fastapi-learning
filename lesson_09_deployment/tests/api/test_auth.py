from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import select

from app.core.config import Settings
from app.core.security import create_access_token
from app.models.user import User
from tests.conftest import API, PASSWORD


async def get_user(db_session, email: str) -> User:
    return await db_session.scalar(select(User).where(User.email == email))


# ---------------- register ----------------
async def test_register_returns_user_without_password(client):
    r = await client.post(f"{API}/auth/register", json={"email": "New@Example.com", "password": PASSWORD})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "new@example.com"
    assert "password" not in body and "hashed_password" not in body


async def test_password_is_hashed_in_db(client, db_session):
    await client.post(f"{API}/auth/register", json={"email": "h@example.com", "password": PASSWORD})
    user = await get_user(db_session, "h@example.com")
    assert user.hashed_password.startswith("$argon2")


async def test_duplicate_email_409(client):
    body = {"email": "dup@example.com", "password": PASSWORD}
    assert (await client.post(f"{API}/auth/register", json=body)).status_code == 201
    body["email"] = "DUP@example.com"
    assert (await client.post(f"{API}/auth/register", json=body)).status_code == 409


async def test_register_validation(client):
    bad = [
        {"email": "not-an-email", "password": PASSWORD},
        {"email": "a@b.com", "password": "short"},
        {"email": "a@b.com", "password": "x" * 129},
    ]
    for body in bad:
        assert (await client.post(f"{API}/auth/register", json=body)).status_code == 422


# ---------------- background task ----------------
async def test_register_sends_welcome_email_in_background(client, fake_email):
    await client.post(f"{API}/auth/register", json={"email": "w@example.com", "password": PASSWORD})
    # ASGITransport waits until background tasks finish, so the email is already "sent"
    assert fake_email.outbox == [
        {"to": "w@example.com", "subject": "Welcome!", "body": "Hi w@example.com, thanks for joining."}
    ]


async def test_no_email_when_registration_fails(client, fake_email):
    body = {"email": "d@example.com", "password": PASSWORD}
    await client.post(f"{API}/auth/register", json=body)
    await client.post(f"{API}/auth/register", json=body)          # 409
    assert len(fake_email.outbox) == 1


# ---------------- login & tokens ----------------
async def test_login_wrong_password_and_unknown_email_same_error(client, alice):
    r1 = await client.post(f"{API}/auth/login", data={"username": "alice@example.com", "password": "wrong-pass"})
    r2 = await client.post(f"{API}/auth/login", data={"username": "nobody@example.com", "password": "wrong-pass"})
    assert r1.status_code == r2.status_code == 401
    # Same code + message (request_id differs per request, so compare only these)
    e1, e2 = r1.json()["error"], r2.json()["error"]
    assert (e1["code"], e1["message"]) == (e2["code"], e2["message"]) == ("not_authenticated", "Incorrect email or password")


async def test_me(client, alice):
    r = await client.get(f"{API}/users/me", headers=alice)
    assert r.json()["email"] == "alice@example.com"


async def test_me_without_token(client):
    r = await client.get(f"{API}/users/me")
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


async def test_expired_token(client, alice, test_settings):
    expired = jwt.encode(
        {"sub": "1", "type": "access", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        test_settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
    )
    assert (await client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {expired}"})).status_code == 401


async def test_token_signed_with_other_secret(client, alice):
    forged = Settings(jwt_secret_key="attacker-secret-key-that-is-long-enough-0123456789", _env_file=None)
    token = create_access_token(1, forged)
    assert (await client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401


async def test_token_for_disabled_user_rejected(client, alice, db_session):
    user = await get_user(db_session, "alice@example.com")
    user.is_active = False
    await db_session.commit()
    assert (await client.get(f"{API}/users/me", headers=alice)).status_code == 401


async def test_admin_route_requires_superuser(client, alice, admin):
    assert (await client.get(f"{API}/admin/users")).status_code == 401
    assert (await client.get(f"{API}/admin/users", headers=alice)).status_code == 403
    r = await client.get(f"{API}/admin/users", headers=admin)
    assert r.status_code == 200 and len(r.json()) == 2
