from app import check_config


def test_ok_config(monkeypatch, capsys):
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert check_config.main() == 0
    assert "config OK" in capsys.readouterr().out


def test_unsafe_production_config_exits_1(monkeypatch, capsys):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///./app.db")
    assert check_config.main() == 1
    err = capsys.readouterr().err
    assert "refusing to start" in err and "SQLite" in err
