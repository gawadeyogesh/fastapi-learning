"""
Security helpers: password hashing + JWT tokens.
"""
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from anyio import to_thread
from pwdlib import PasswordHash

from app.core.config import Settings

# ---------------------------------------------------------------------------
# PASSWORDS
# ---------------------------------------------------------------------------
password_hash = PasswordHash.recommended()   # argon2


def hash_password(plain: str) -> str:
    return password_hash.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return password_hash.verify(plain, hashed)


# NEW in Lesson 6 - async versions.
# Argon2 is CPU-heavy on purpose (~50-100 ms). Calling it directly inside an
# `async def` would FREEZE the event loop -> every other request waits.
# to_thread.run_sync moves the work to a worker thread, and the event loop
# keeps serving other requests meanwhile.
async def hash_password_async(plain: str) -> str:
    return await to_thread.run_sync(hash_password, plain)


async def verify_password_async(plain: str, hashed: str) -> bool:
    return await to_thread.run_sync(verify_password, plain, hashed)


DUMMY_HASH = hash_password("dummy-password-for-timing")


# ---------------------------------------------------------------------------
# JWT ACCESS TOKENS (fast, pure CPU, microseconds -> fine to call directly)
# ---------------------------------------------------------------------------
class InvalidTokenError(Exception):
    pass


def create_access_token(subject: str | int, settings: Settings, extra: dict[str, Any] | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "type": "access",
        **(extra or {}),
    }
    return jwt.encode(payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "type"]},
        )
    except jwt.PyJWTError as e:
        raise InvalidTokenError(str(e)) from e
    if payload.get("type") != "access":
        raise InvalidTokenError("Wrong token type")
    return payload
