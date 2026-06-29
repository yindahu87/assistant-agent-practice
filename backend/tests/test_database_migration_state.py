import pytest
from sqlalchemy import text

from customer_agent.core.config import Settings
from customer_agent.core.database import (
    DatabaseMigrationError,
    create_engine_for_url,
    ensure_database_schema_ready,
    get_alembic_head_revision,
)


def record_alembic_revision(engine, revision: str) -> None:
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        connection.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:revision)"),
            {"revision": revision},
        )


def test_sqlite_database_skips_migration_state_check(monkeypatch) -> None:
    engine = create_engine_for_url("sqlite:///:memory:")

    def fail_if_called(*args: object, **kwargs: object) -> str:
        raise AssertionError("SQLite local bootstrap should not check Alembic state")

    monkeypatch.setattr(
        "customer_agent.core.database.get_database_current_revision",
        fail_if_called,
    )

    ensure_database_schema_ready(
        settings=Settings(database_url="sqlite:///./customer_agent.db"),
        target_engine=engine,
    )


def test_non_sqlite_database_passes_when_current_revision_matches_head() -> None:
    engine = create_engine_for_url("sqlite:///:memory:")
    record_alembic_revision(engine, get_alembic_head_revision())

    ensure_database_schema_ready(
        settings=Settings(database_url="postgresql+psycopg://user:pass@example.invalid/db"),
        target_engine=engine,
    )


def test_non_sqlite_database_fails_when_revision_is_behind_head() -> None:
    engine = create_engine_for_url("sqlite:///:memory:")
    record_alembic_revision(engine, "old_revision")

    with pytest.raises(DatabaseMigrationError, match="Database schema is not at Alembic head"):
        ensure_database_schema_ready(
            settings=Settings(database_url="postgresql+psycopg://user:pass@example.invalid/db"),
            target_engine=engine,
        )
