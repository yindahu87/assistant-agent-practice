from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from customer_agent.core.database import (
    create_engine_for_url,
    create_session_factory,
    initialize_database,
)
from customer_agent.domain.enums import RefundStatus
from customer_agent.persistence.repositories import RefundRepository
from customer_agent.refunds.schemas import RefundRecordCreate


def make_repository(database_path: Path):
    engine = create_engine_for_url(f"sqlite:///{database_path}")
    initialize_database(engine)
    return RefundRepository(create_session_factory(engine)), engine


def test_refund_record_survives_repository_recreation() -> None:
    database_path = Path(".pytest-refund") / f"{uuid4().hex}.db"
    database_path.parent.mkdir(exist_ok=True)
    repository, engine = make_repository(database_path)
    executed_at = datetime.now(UTC)

    try:
        created = repository.save(
            RefundRecordCreate(
                refund_id="refund_1",
                refund_status=RefundStatus.SUCCEEDED,
                order_id="ORD-20260623-0917",
                amount=Decimal("1269.00"),
                currency="CNY",
                conversation_id="conv_1",
                trace_id="trace_1",
                approval_id="approval_1",
                idempotency_key="execute_refund:approval_1",
                tool_name="execute_refund",
                executed_at=executed_at,
            )
        )

        recreated, recreated_engine = make_repository(database_path)
        try:
            loaded = recreated.get("refund_1")
        finally:
            recreated_engine.dispose()

        assert created.refund_id == "refund_1"
        assert loaded is not None
        assert loaded.refund_status == RefundStatus.SUCCEEDED
        assert loaded.order_id == "ORD-20260623-0917"
        assert loaded.amount == Decimal("1269.00")
        assert loaded.approval_id == "approval_1"
        assert loaded.idempotency_key == "execute_refund:approval_1"
        assert loaded.executed_at == executed_at
    finally:
        engine.dispose()
        database_path.unlink(missing_ok=True)


def test_refund_record_can_be_loaded_by_approval_id() -> None:
    database_path = Path(".pytest-refund") / f"{uuid4().hex}.db"
    database_path.parent.mkdir(exist_ok=True)
    repository, engine = make_repository(database_path)
    try:
        repository.save(
            RefundRecordCreate(
                refund_id="refund_approval_lookup",
                refund_status=RefundStatus.SUCCEEDED,
                order_id="ORD-20260623-0917",
                amount=Decimal("1269.00"),
                currency="CNY",
                conversation_id="conv_1",
                trace_id="trace_1",
                approval_id="approval_lookup",
                idempotency_key="execute_refund:approval_lookup",
                tool_name="execute_refund",
            )
        )

        recreated, recreated_engine = make_repository(database_path)
        try:
            loaded = recreated.get_by_approval_id("approval_lookup")
        finally:
            recreated_engine.dispose()

        assert loaded is not None
        assert loaded.refund_id == "refund_approval_lookup"
        assert loaded.refund_status == RefundStatus.SUCCEEDED
    finally:
        engine.dispose()
        database_path.unlink(missing_ok=True)
