from datetime import timedelta

from customer_agent.core.database import create_engine_for_url, create_session_factory, initialize_database
from customer_agent.persistence.repositories import AgentMessageIdempotencyRepository


def make_repository(processing_timeout: timedelta) -> AgentMessageIdempotencyRepository:
    engine = create_engine_for_url("sqlite:///:memory:")
    initialize_database(engine)
    return AgentMessageIdempotencyRepository(
        create_session_factory(engine),
        processing_timeout=processing_timeout,
    )


def test_processing_idempotency_key_blocks_immediate_duplicate() -> None:
    repository = make_repository(processing_timeout=timedelta(minutes=5))
    first = repository.reserve(
        conversation_id="conv_processing",
        customer_id="customer_1",
        idempotency_key="client_msg_1",
        request_hash="sha256:same",
    )
    second = repository.reserve(
        conversation_id="conv_processing",
        customer_id="customer_1",
        idempotency_key="client_msg_1",
        request_hash="sha256:same",
    )

    assert first.state == "reserved"
    assert second.state == "processing"


def test_stale_processing_idempotency_key_can_be_reserved_again() -> None:
    repository = make_repository(processing_timeout=timedelta(seconds=0))
    first = repository.reserve(
        conversation_id="conv_stale",
        customer_id="customer_1",
        idempotency_key="client_msg_1",
        request_hash="sha256:same",
    )
    second = repository.reserve(
        conversation_id="conv_stale",
        customer_id="customer_1",
        idempotency_key="client_msg_1",
        request_hash="sha256:same",
    )

    assert first.state == "reserved"
    assert second.state == "reserved"


def test_recent_failed_idempotency_key_is_not_immediately_replayed() -> None:
    repository = make_repository(processing_timeout=timedelta(minutes=5))
    first = repository.reserve(
        conversation_id="conv_failed",
        customer_id="customer_1",
        idempotency_key="client_msg_1",
        request_hash="sha256:same",
    )
    repository.fail(
        conversation_id="conv_failed",
        customer_id="customer_1",
        idempotency_key="client_msg_1",
        error_detail="RuntimeError",
    )
    second = repository.reserve(
        conversation_id="conv_failed",
        customer_id="customer_1",
        idempotency_key="client_msg_1",
        request_hash="sha256:same",
    )

    assert first.state == "reserved"
    assert second.state == "failed"
