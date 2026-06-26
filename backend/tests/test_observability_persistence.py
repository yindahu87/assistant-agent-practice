from customer_agent.core.database import (
    create_engine_for_url,
    create_session_factory,
    initialize_database,
)
from customer_agent.observability.schemas import ObservabilityAuditEvent
from customer_agent.observability.store import ObservabilityStore
from customer_agent.persistence.repositories import ObservabilityRepository


def make_store(tmp_path) -> ObservabilityStore:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'agent.db'}")
    initialize_database(engine)
    return ObservabilityStore(ObservabilityRepository(create_session_factory(engine)))


def test_audit_event_survives_store_recreation(tmp_path) -> None:
    store = make_store(tmp_path)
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

    snapshot = make_store(tmp_path).snapshot("conv_1")

    assert [event.action for event in snapshot.audit_events] == ["approval.created"]
    assert snapshot.audit_events[0].trace_id == "trace_1"


def test_metric_increment_survives_store_recreation(tmp_path) -> None:
    store = make_store(tmp_path)
    store.increment_metric("conv_1", "request_count")
    store.increment_metric("conv_1", "request_count")

    snapshot = make_store(tmp_path).snapshot("conv_1")

    assert snapshot.metrics["request_count"] == 2
