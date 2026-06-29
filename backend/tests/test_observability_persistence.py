from pathlib import Path
from uuid import uuid4

from customer_agent.core.database import (
    create_engine_for_url,
    create_session_factory,
    initialize_database,
)
from customer_agent.observability.schemas import ObservabilityAuditEvent
from customer_agent.observability.store import ObservabilityStore
from customer_agent.persistence.repositories import ObservabilityRepository


def make_database_path() -> Path:
    database_path = Path(".pytest-persistence") / f"{uuid4().hex}.db"
    database_path.parent.mkdir(exist_ok=True)
    return database_path


def make_store(database_path: Path) -> tuple[ObservabilityStore, object]:
    engine = create_engine_for_url(f"sqlite:///{database_path}")
    initialize_database(engine)
    return ObservabilityStore(ObservabilityRepository(create_session_factory(engine))), engine


def test_audit_event_survives_store_recreation() -> None:
    database_path = make_database_path()
    engines = []
    try:
        store, engine = make_store(database_path)
        engines.append(engine)
        store.record_audit_event(
            "conv_1",
            ObservabilityAuditEvent(
                action="approval.created",
                actor="agent",
                detail="risk=high",
                trace_id="trace_1",
                resource_type="order",
                resource_id="ORD-1",
            ),
        )

        recreated, engine = make_store(database_path)
        engines.append(engine)
        snapshot = recreated.snapshot("conv_1")

        assert [event.action for event in snapshot.audit_events] == ["approval.created"]
        assert snapshot.audit_events[0].trace_id == "trace_1"
    finally:
        for engine in engines:
            engine.dispose()
        database_path.unlink(missing_ok=True)


def test_metric_increment_survives_store_recreation() -> None:
    database_path = make_database_path()
    engines = []
    try:
        store, engine = make_store(database_path)
        engines.append(engine)
        store.increment_metric("conv_1", "request_count")
        store.increment_metric("conv_1", "request_count")

        recreated, engine = make_store(database_path)
        engines.append(engine)
        snapshot = recreated.snapshot("conv_1")

        assert snapshot.metrics["request_count"] == 2
    finally:
        for engine in engines:
            engine.dispose()
        database_path.unlink(missing_ok=True)
