from pathlib import Path
from uuid import uuid4

from sqlalchemy import inspect, text

from customer_agent.core.database import (
    create_engine_for_url,
    create_session_factory,
    initialize_database,
)


def make_database_path() -> Path:
    database_path = Path(".pytest-persistence") / f"{uuid4().hex}.db"
    database_path.parent.mkdir(exist_ok=True)
    return database_path


def test_initialize_database_creates_runtime_tables() -> None:
    database_path = make_database_path()
    database_url = f"sqlite:///{database_path}"
    engine = create_engine_for_url(database_url)

    try:
        initialize_database(engine)

        tables = set(inspect(engine).get_table_names())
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
        engine.dispose()
        database_path.unlink(missing_ok=True)


def test_session_factory_can_round_trip_connection() -> None:
    database_path = make_database_path()
    database_url = f"sqlite:///{database_path}"
    engine = create_engine_for_url(database_url)
    try:
        initialize_database(engine)
        session_factory = create_session_factory(engine)

        with session_factory() as session:
            assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        engine.dispose()
        database_path.unlink(missing_ok=True)
