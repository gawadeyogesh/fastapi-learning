"""The app must REFUSE to start with an unsafe production configuration."""
import pytest
from pydantic import ValidationError

from app.core.config import Settings

GOOD = {
    "environment": "production",
    "jwt_secret_key": "x" * 64,
    "database_url": "postgresql+asyncpg://u:p@db:5432/items",
    "debug": False,
    "cors_origins": ["https://app.example.com"],
    "_env_file": None,
}


def test_safe_production_config_is_accepted():
    assert Settings(**GOOD).is_production


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"jwt_secret_key": "dev-only-change-me-in-env-file-0123456789abcdef"}, "JWT_SECRET_KEY"),
        ({"jwt_secret_key": "short"}, "JWT_SECRET_KEY"),
        ({"debug": True}, "DEBUG"),
        ({"database_url": "sqlite+aiosqlite:///./app.db"}, "SQLite"),
        ({"cors_origins": ["*"]}, "CORS_ORIGINS"),
    ],
    ids=["default-secret", "short-secret", "debug-on", "sqlite", "cors-star"],
)
def test_unsafe_production_config_is_refused(override, message):
    with pytest.raises(ValidationError, match=message):
        Settings(**(GOOD | override))


def test_all_problems_reported_at_once():
    """One startup failure lists EVERYTHING to fix (not one problem per restart)."""
    with pytest.raises(ValidationError) as exc:
        Settings(environment="production", debug=True, _env_file=None)
    text = str(exc.value)
    assert "JWT_SECRET_KEY" in text and "DEBUG" in text and "SQLite" in text


def test_development_allows_defaults():
    assert not Settings(_env_file=None).is_production


def test_typo_in_environment_is_an_error():
    with pytest.raises(ValidationError):
        Settings(environment="prodution", _env_file=None)
