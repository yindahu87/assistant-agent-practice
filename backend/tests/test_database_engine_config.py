import tomllib
from pathlib import Path

from customer_agent.core.config import Settings
from customer_agent.core import database


def test_backend_declares_psycopg_driver_dependency() -> None:
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))

    assert "psycopg[binary]>=3.2,<4.0" in pyproject["project"]["dependencies"]


def test_postgresql_engine_uses_configured_pool_settings(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_create_engine(database_url: str, **kwargs: object) -> object:
        captured["database_url"] = database_url
        captured.update(kwargs)
        return object()

    settings = Settings(
        db_pool_size=7,
        db_max_overflow=3,
        db_pool_timeout_seconds=12,
        db_pool_recycle_seconds=900,
        db_pool_pre_ping=False,
    )
    monkeypatch.setattr(database, "create_engine", fake_create_engine)

    database.create_engine_for_url(
        "postgresql+psycopg://customer_agent:secret@example.invalid:5432/customer_agent",
        settings=settings,
    )

    assert captured == {
        "database_url": "postgresql+psycopg://customer_agent:secret@example.invalid:5432/customer_agent",
        "pool_size": 7,
        "max_overflow": 3,
        "pool_timeout": 12,
        "pool_recycle": 900,
        "pool_pre_ping": False,
        "future": True,
    }


def test_sqlite_engine_keeps_local_connect_args_without_pool_settings(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_create_engine(database_url: str, **kwargs: object) -> object:
        captured["database_url"] = database_url
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(database, "create_engine", fake_create_engine)

    database.create_engine_for_url("sqlite:///./customer_agent.db")

    assert captured == {
        "database_url": "sqlite:///./customer_agent.db",
        "connect_args": {"check_same_thread": False},
        "future": True,
    }
