"""Unit tests for core/security.py - no HTTP, no DB."""
import pytest

from app.core.config import Settings
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

S = Settings(jwt_secret_key="unit-test-secret-key-long-enough-for-hs256-0123456789", _env_file=None)


def test_hash_is_salted_and_verifiable():
    h1, h2 = hash_password("secret123"), hash_password("secret123")
    assert h1 != h2                         # random salt
    assert verify_password("secret123", h1)
    assert not verify_password("wrong", h1)


def test_token_roundtrip():
    payload = decode_access_token(create_access_token(42, S), S)
    assert payload["sub"] == "42" and payload["type"] == "access"


def test_tampered_token_rejected():
    token = create_access_token(42, S)
    header, body, sig = token.split(".")
    with pytest.raises(InvalidTokenError):
        decode_access_token(f"{header}.{body}.{sig[:-2]}xx", S)
