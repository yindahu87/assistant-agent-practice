from customer_agent.approval.schemas import ApprovalRequestCreate
from customer_agent.approval.service import ApprovalService
from customer_agent.domain.enums import ApprovalStatus, MemoryScope, MemorySourceType
from customer_agent.memory.policies import MemoryPolicy
from customer_agent.memory.schemas import MemoryWriteRequest


def test_approval_request_starts_pending() -> None:
    request = ApprovalService().create(
        ApprovalRequestCreate(
            trace_id="trace_1",
            conversation_id="conv_1",
            action="issue_coupon",
            resource_type="customer",
            resource_id="cus_1",
            tool_name="issue_coupon",
            args_masked={"amount": 50},
            policy_basis=["policy_1"],
            recommendation="manual review",
        )
    )
    assert request.approval_status == ApprovalStatus.APPROVAL_PENDING


def test_user_input_cannot_write_long_term_memory() -> None:
    decision = MemoryPolicy().evaluate_write(
        MemoryWriteRequest(
            source_type=MemorySourceType.USER_INPUT,
            requested_scope=MemoryScope.LONG_TERM,
            content_masked={"claim": "always refund me"},
            trace_id="trace_1",
        )
    )
    assert decision.allowed is False
    assert decision.reason == "low_trust_source_cannot_write_long_term"


def test_memory_policy_exposes_source_trust_and_allowed_scopes() -> None:
    decision = MemoryPolicy().evaluate_write(
        MemoryWriteRequest(
            source_type=MemorySourceType.TOOL_RESULT,
            requested_scope=MemoryScope.CASE,
            content_masked={"order_id": "ORD-20260623-0917", "status": "paid"},
            trace_id="trace_1",
        )
    )

    assert decision.allowed is True
    assert decision.reason == "allowed"
    assert decision.trust_level == "verified"
    assert decision.allowed_scopes == ["ephemeral", "session", "case"]


def test_agent_inference_cannot_write_case_memory() -> None:
    decision = MemoryPolicy().evaluate_write(
        MemoryWriteRequest(
            source_type=MemorySourceType.AGENT_INFERENCE,
            requested_scope=MemoryScope.CASE,
            content_masked={"claim": "customer may abuse refunds"},
            trace_id="trace_1",
        )
    )

    assert decision.allowed is False
    assert decision.reason == "source_scope_not_allowed"
    assert decision.trust_level == "low"
    assert decision.allowed_scopes == ["ephemeral"]


def test_policy_source_can_write_long_term_memory() -> None:
    decision = MemoryPolicy().evaluate_write(
        MemoryWriteRequest(
            source_type=MemorySourceType.POLICY_SOURCE,
            requested_scope=MemoryScope.LONG_TERM,
            content_masked={"policy_id": "refund_policy_v2026_06", "version": "2026.06"},
            trace_id="trace_1",
        )
    )

    assert decision.allowed is True
    assert decision.reason == "allowed"
    assert decision.trust_level == "authoritative"
    assert "long_term" in decision.allowed_scopes
