from sqlalchemy import inspect, text

from customer_agent.core.database import (
    create_engine_for_url,
    create_session_factory,
    initialize_database,
)


def test_initialize_database_creates_runtime_tables(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'agent.db'}"
    engine = create_engine_for_url(database_url)

    initialize_database(engine)

    tables = set(inspect(engine).get_table_names())
    assert {
        "approval_requests",
        "controlled_execution_keys",
        "audit_events",
        "metric_events",
    }.issubset(tables)


def test_session_factory_can_round_trip_connection(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'agent.db'}"
    engine = create_engine_for_url(database_url)
    initialize_database(engine)
    session_factory = create_session_factory(engine)

    with session_factory() as session:
        assert session.execute(text("SELECT 1")).scalar_one() == 1
