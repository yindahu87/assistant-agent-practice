from customer_agent.approval.execution import ApprovalExecutionService
from customer_agent.approval.schemas import ApprovalRequest
from customer_agent.core.database import (
    create_engine_for_url,
    create_session_factory,
    initialize_database,
)
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.persistence.repositories import ExecutionRepository


def make_execution_service(tmp_path) -> ApprovalExecutionService:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'agent.db'}")
    initialize_database(engine)
    return ApprovalExecutionService(ExecutionRepository(create_session_factory(engine)))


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


def test_idempotency_key_survives_service_recreation(tmp_path) -> None:
    first = make_execution_service(tmp_path).execute(approved_request())
    second = make_execution_service(tmp_path).execute(approved_request())

    assert first.status == "success"
    assert second.status == "blocked"
    assert second.block_reason == "idempotency_key_reused"
