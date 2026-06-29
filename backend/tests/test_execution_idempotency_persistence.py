from pathlib import Path
from uuid import uuid4

from customer_agent.approval.execution import ApprovalExecutionService
from customer_agent.approval.schemas import ApprovalRequest
from customer_agent.core.database import (
    create_engine_for_url,
    create_session_factory,
    initialize_database,
)
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.persistence.repositories import ExecutionRepository, RefundRepository


def make_execution_service(database_path: Path):
    engine = create_engine_for_url(f"sqlite:///{database_path}")
    initialize_database(engine)
    session_factory = create_session_factory(engine)
    return (
        ApprovalExecutionService(
            ExecutionRepository(session_factory),
            RefundRepository(session_factory),
        ),
        engine,
    )


def approved_request() -> ApprovalRequest:
    return ApprovalRequest(
        approval_id="approval_1",
        trace_id="trace_1",
        conversation_id="conv_1",
        action="refund_review",
        resource_type="order",
        resource_id="ORD-1",
        tool_name="execute_refund",
        args_masked={"order_id": "ORD-1", "amount": 1269},
        policy_basis=["citation"],
        recommendation="manual review",
        approval_status=ApprovalStatus.APPROVAL_APPROVED,
    )


def test_idempotency_key_survives_service_recreation() -> None:
    database_path = Path(".pytest-execution") / f"{uuid4().hex}.db"
    database_path.parent.mkdir(exist_ok=True)
    service, engine = make_execution_service(database_path)
    try:
        first = service.execute(approved_request())
        recreated_service, recreated_engine = make_execution_service(database_path)
        try:
            second = recreated_service.execute(approved_request())
        finally:
            recreated_engine.dispose()
    finally:
        engine.dispose()
        database_path.unlink(missing_ok=True)

    assert first.status == "success"
    assert second.status == "blocked"
    assert second.block_reason == "idempotency_key_reused"
