from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import Settings
from app.core.security import create_access_token
from app.models.user import User
from tests.conftest import API, PASSWORD, login


# ---------------- register ----------------
def test_register_returns_user_without_password(client):
    r = client.post(f"{API}/auth/register", json={"email": "New@Example.com", "password": PASSWORD})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "new@example.com"          # normalised to lower-case
    assert "password" not in body and "hashed_password" not in body


def test_password_is_hashed_in_db(client, db_session):
    client.post(f"{API}/auth/register", json={"email": "h@example.com", "password": PASSWORD})
    user = db_session.query(User).filter_by(email="h@example.com").one()
    assert user.hashed_password != PASSWORD
    assert user.hashed_password.startswith("$argon2")


def test_duplicate_email_409(client):
    body = {"email": "dup@example.com", "password": PASSWORD}
    assert client.post(f"{API}/auth/register", json=body).status_code == 201
    body["email"] = "DUP@example.com"                   # same email, different case
    assert client.post(f"{API}/auth/register", json=body).status_code == 409


def test_register_validation(client):
    assert client.post(f"{API}/auth/register", json={"email": "not-an-email", "password": PASSWORD}).status_code == 422
    assert client.post(f"{API}/auth/register", json={"email": "a@b.com", "password": "short"}).status_code == 422
    assert client.post(f"{API}/auth/register", json={"email": "a@b.com", "password": "x" * 129}).status_code == 422


# ---------------- login ----------------
def test_login_success(client, alice):
    r = client.post(f"{API}/auth/login", data={"username": "alice@example.com", "password": PASSWORD})
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 5 * 60


def test_login_wrong_password_and_unknown_email_same_error(client, alice):
    r1 = client.post(f"{API}/auth/login", data={"username": "alice@example.com", "password": "wrong-pass"})
    r2 = client.post(f"{API}/auth/login", data={"username": "nobody@example.com", "password": "wrong-pass"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()          # no hint whether the email exists


def test_login_inactive_user(client, alice, db_session):
    user = db_session.query(User).filter_by(email="alice@example.com").one()
    user.is_active = False
    db_session.commit()
    r = client.post(f"{API}/auth/login", data={"username": "alice@example.com", "password": PASSWORD})
    assert r.status_code == 401


# ---------------- /users/me & token checks ----------------
def test_me(client, alice):
    r = client.get(f"{API}/users/me", headers=alice)
    assert r.status_code == 200 and r.json()["email"] == "alice@example.com"


def test_me_without_token(client):
    r = client.get(f"{API}/users/me")
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_garbage_token(client):
    assert client.get(f"{API}/users/me", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401


def test_expired_token(client, alice, test_settings):
    expired = jwt.encode(
        {"sub": "1", "type": "access", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        test_settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
    )
    assert client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_token_signed_with_other_secret(client, alice):
    # Settings(...) validates input (str -> SecretStr). model_copy(update=...) would NOT.
    forged = Settings(jwt_secret_key="attacker-secret-key-that-is-long-enough-0123456789", _env_file=None)
    token = create_access_token(1, forged)
    assert client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_alg_none_attack_rejected(client, alice):
    token = jwt.encode({"sub": "1", "type": "access", "exp": 9999999999}, key=None, algorithm="none")
    assert client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_token_for_disabled_user_rejected(client, alice, db_session):
    user = db_session.query(User).filter_by(email="alice@example.com").one()
    user.is_active = False
    db_session.commit()
    assert client.get(f"{API}/users/me", headers=alice).status_code == 401


# ---------------- admin ----------------
def test_admin_route_requires_superuser(client, alice, admin):
    assert client.get(f"{API}/admin/users").status_code == 401        # not logged in
    assert client.get(f"{API}/admin/users", headers=alice).status_code == 403   # logged in, not admin
    r = client.get(f"{API}/admin/users", headers=admin)
    assert r.status_code == 200 and len(r.json()) == 2
