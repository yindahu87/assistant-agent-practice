from customer_agent.approval.schemas import ApprovalDecisionCreate, ApprovalRequestCreate
from customer_agent.approval.service import ApprovalService
from customer_agent.core.database import (
    create_engine_for_url,
    create_session_factory,
    initialize_database,
)
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.persistence.repositories import ApprovalRepository


def make_service(tmp_path) -> ApprovalService:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'agent.db'}")
    initialize_database(engine)
    return ApprovalService(ApprovalRepository(create_session_factory(engine)))


def test_approval_survives_service_recreation(tmp_path) -> None:
    service = make_service(tmp_path)
    created = service.create(
        ApprovalRequestCreate(
            trace_id="trace_1",
            conversation_id="conv_1",
            action="refund_review",
            resource_type="order",
            resource_id="ORD-1",
            tool_name="execute_refund",
            args_masked={"order_id": "ORD-1", "amount": 1269},
            policy_basis=["refund_policy_v2026_06@2026.06#refund-auto-limit"],
            recommendation="manual review",
        )
    )

    recreated = make_service(tmp_path)
    loaded = recreated.get(created.approval_id)

    assert loaded is not None
    assert loaded.approval_id == created.approval_id
    assert loaded.args_masked["amount"] == 1269
    assert loaded.policy_basis == ["refund_policy_v2026_06@2026.06#refund-auto-limit"]


def test_approval_decision_is_persisted(tmp_path) -> None:
    service = make_service(tmp_path)
    created = service.create(
        ApprovalRequestCreate(
            trace_id="trace_1",
            conversation_id="conv_1",
            action="refund_review",
            resource_type="order",
            resource_id="ORD-1",
            tool_name="execute_refund",
            args_masked={"order_id": "ORD-1", "amount": 1269},
            policy_basis=["citation"],
            recommendation="manual review",
        )
    )

    service.approve(created.approval_id, ApprovalDecisionCreate(approver_id="lead_1", comment="ok"))
    loaded = make_service(tmp_path).get(created.approval_id)

    assert loaded is not None
    assert loaded.approval_status == ApprovalStatus.APPROVAL_APPROVED
    assert loaded.approver_id == "lead_1"
    assert loaded.decision_comment == "ok"
