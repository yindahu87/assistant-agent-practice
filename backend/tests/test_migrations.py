import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect


def test_alembic_configuration_exists() -> None:
    backend_root = Path(__file__).resolve().parents[1]

    assert (backend_root / "alembic.ini").exists()
    assert (backend_root / "migrations" / "env.py").exists()


def test_alembic_upgrade_creates_runtime_tables() -> None:
    backend_root = Path(__file__).resolve().parents[1]
    database_path = backend_root / "test_migration_agent.db"
    database_path.unlink(missing_ok=True)
    database_url = f"sqlite:///{database_path}"
    env = os.environ.copy()
    env.update({"CUSTOMER_AGENT_DATABASE_URL": database_url, "PYTHONPATH": "src"})

    try:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=backend_root,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        engine = create_engine(database_url)
        try:
            tables = set(inspect(engine).get_table_names())
        finally:
            engine.dispose()
        assert {
            "approval_requests",
            "controlled_execution_keys",
            "refund_requests",
            "refund_records",
            "audit_events",
            "metric_events",
            "conversations",
            "conversation_messages",
            "agent_message_idempotency_keys",
        }.issubset(tables)
    finally:
        database_path.unlink(missing_ok=True)
