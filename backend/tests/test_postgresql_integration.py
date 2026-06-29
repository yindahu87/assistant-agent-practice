import os
import subprocess
import sys
import tomllib
from importlib.util import find_spec
from pathlib import Path
from urllib.parse import urlparse

import pytest
from sqlalchemy import create_engine, text

from customer_agent.core.database import get_alembic_head_revision


POSTGRES_INTEGRATION_ENV = "CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL"


def test_postgres_integration_marker_is_registered() -> None:
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))

    markers = pyproject["tool"]["pytest"]["ini_options"]["markers"]

    assert any(marker.startswith("postgres_integration:") for marker in markers)


def get_postgres_integration_url() -> str:
    database_url = os.getenv(POSTGRES_INTEGRATION_ENV)

    if not database_url:
        pytest.skip(f"{POSTGRES_INTEGRATION_ENV} is not set")

    if find_spec("psycopg") is None:
        pytest.skip("psycopg is not installed in the current backend environment")

    parsed_url = urlparse(database_url)
    if parsed_url.hostname not in {"127.0.0.1", "localhost"} or parsed_url.port != 55432:
        pytest.skip(f"{POSTGRES_INTEGRATION_ENV} must point to local 127.0.0.1:55432 test database")

    return database_url


def reset_local_postgres_schema(database_url: str) -> None:
    engine = create_engine(database_url, future=True)
    try:
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))
    finally:
        engine.dispose()


def run_backend_python(code: str, database_url: str) -> subprocess.CompletedProcess[str]:
    backend_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.update({"CUSTOMER_AGENT_DATABASE_URL": database_url, "PYTHONPATH": "src"})
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=backend_root,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def run_alembic_upgrade(database_url: str) -> subprocess.CompletedProcess[str]:
    backend_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.update({"CUSTOMER_AGENT_DATABASE_URL": database_url, "PYTHONPATH": "src"})
    return subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend_root,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


@pytest.mark.postgres_integration
def test_postgres_integration_tests_skip_without_database_url() -> None:
    database_url = get_postgres_integration_url()

    assert database_url.startswith("postgresql+psycopg://")


@pytest.mark.postgres_integration
def test_postgres_alembic_upgrade_reaches_head_revision() -> None:
    database_url = get_postgres_integration_url()
    reset_local_postgres_schema(database_url)

    result = run_alembic_upgrade(database_url)

    assert result.returncode == 0, result.stderr
    engine = create_engine(database_url, future=True)
    try:
        with engine.connect() as connection:
            current_revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    finally:
        engine.dispose()
    assert current_revision == get_alembic_head_revision()


@pytest.mark.postgres_integration
def test_postgres_create_app_starts_after_migrations() -> None:
    database_url = get_postgres_integration_url()
    reset_local_postgres_schema(database_url)
    migration_result = run_alembic_upgrade(database_url)
    assert migration_result.returncode == 0, migration_result.stderr

    result = run_backend_python("from customer_agent.main import create_app; create_app()", database_url)

    assert result.returncode == 0, result.stderr


@pytest.mark.postgres_integration
def test_postgres_create_app_fails_fast_before_migrations() -> None:
    database_url = get_postgres_integration_url()
    reset_local_postgres_schema(database_url)

    result = run_backend_python("from customer_agent.main import create_app; create_app()", database_url)

    assert result.returncode != 0
    assert "DatabaseMigrationError" in result.stderr
