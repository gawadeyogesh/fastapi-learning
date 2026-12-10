"""
Security helpers: password hashing + JWT tokens.
Pure functions, no FastAPI -> easy to unit-test.
"""
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings

# ---------------------------------------------------------------------------
# PASSWORDS
# ---------------------------------------------------------------------------
# NEVER store plain passwords. Store a HASH (one-way): even if the DB leaks,
# attackers can't read passwords.
# Argon2 = modern, slow-on-purpose algorithm (makes brute-force expensive).
# Each hash includes a random SALT -> same password gives different hashes.
password_hash = PasswordHash.recommended()   # argon2


def hash_password(plain: str) -> str:
    return password_hash.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return password_hash.verify(plain, hashed)


# Used when the email does NOT exist, so login takes the same time either way
# (otherwise attackers can find valid emails by measuring response time).
DUMMY_HASH = hash_password("dummy-password-for-timing")


# ---------------------------------------------------------------------------
# JWT ACCESS TOKENS
# ---------------------------------------------------------------------------
# A JWT is  header.payload.signature  (base64). The payload is READABLE by
# anyone (paste one into jwt.io) -> never put secrets/passwords in it.
# The SIGNATURE proves we created it and nobody changed it.

class InvalidTokenError(Exception):
    pass


def create_access_token(subject: str | int, settings: Settings, extra: dict[str, Any] | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),          # who the token belongs to (user id)
        "iat": now,                   # issued at
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),  # expiry
        "type": "access",
        **(extra or {}),
    }
    return jwt.encode(payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            # ALWAYS pass an explicit list -> blocks the "alg: none" attack
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "type"]},
        )
    except jwt.PyJWTError as e:              # expired, bad signature, malformed...
        raise InvalidTokenError(str(e)) from e
    if payload.get("type") != "access":
        raise InvalidTokenError("Wrong token type")
    return payload
