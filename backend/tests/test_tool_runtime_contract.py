from customer_agent.domain.enums import ApprovalStatus, Intent, ToolRiskLevel
from customer_agent.tool_runtime.registry import ToolDefinition, ToolRegistry
from customer_agent.tool_runtime.runtime import ToolRuntime
from customer_agent.tool_runtime.schemas import ToolCallRequest


def test_unknown_tool_is_blocked() -> None:
    result = ToolRuntime(ToolRegistry()).run(
        ToolCallRequest(
            trace_id="trace_1",
            intent=Intent.REFUND_REQUEST,
            tool_name="missing",
            args={},
            allowed_tools={"get_order"},
        )
    )
    assert result.status == "blocked"
    assert result.block_reason == "tool_not_registered"


def test_high_risk_tool_requires_approval() -> None:
    registry = ToolRegistry()
    registry.register(ToolDefinition("issue_coupon", ToolRiskLevel.HIGH, {"customer_id"}, False, True))
    request = ToolCallRequest(
        trace_id="trace_1",
        intent=Intent.COMPLAINT,
        tool_name="issue_coupon",
        args={"customer_id": "cus_1"},
        allowed_tools={"issue_coupon"},
        approval_status=ApprovalStatus.APPROVAL_PENDING,
    )
    result = ToolRuntime(registry).run(request)
    assert result.status == "blocked"
    assert result.block_reason == "approval_required"
