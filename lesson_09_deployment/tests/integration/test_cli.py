"""
Testing a command-line tool: point it at the TEST database, check output + exit code.
"""
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import cli
from app.services.user_service import UserService


@pytest.fixture
def cli_uses_test_db(db_session, monkeypatch):
    @asynccontextmanager
    async def test_session():
        yield db_session

    monkeypatch.setattr(cli, "AsyncSessionLocal", test_session)
    monkeypatch.setattr(cli, "engine", SimpleNamespace(dispose=AsyncMock()))


async def test_create_superuser(db_session, cli_uses_test_db, capsys):
    exit_code = await cli.create_superuser("Boss@Example.com", "AdminPass123")

    assert exit_code == 0
    assert "Superuser created" in capsys.readouterr().out
    user = await UserService(db_session).get_by_email("boss@example.com")
    assert user is not None and user.is_superuser


async def test_create_superuser_twice_fails(cli_uses_test_db, capsys):
    await cli.create_superuser("boss@example.com", "AdminPass123")
    exit_code = await cli.create_superuser("boss@example.com", "AdminPass123")
    assert exit_code == 1
    assert "already exists" in capsys.readouterr().out


def test_wrong_arguments_print_help(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["app.cli", "oops"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 1
    assert "create-superuser" in capsys.readouterr().out
