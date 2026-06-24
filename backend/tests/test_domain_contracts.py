from customer_agent.domain.enums import ApprovalStatus, Intent, MemorySourceType, ToolRiskLevel
from customer_agent.domain.ids import new_id


def test_external_enum_values_are_stable() -> None:
    assert Intent.REFUND_REQUEST.value == "refund_request"
    assert ToolRiskLevel.HIGH.value == "high"
    assert ApprovalStatus.APPROVAL_SCOPE_MISMATCH.value == "approval_scope_mismatch"
    assert MemorySourceType.AGENT_INFERENCE.value == "agent_inference"


def test_new_id_uses_prefix() -> None:
    value = new_id("trace")
    assert value.startswith("trace_")
    assert len(value) > 20
