from customer_agent.domain.enums import Intent, ToolRiskLevel
from customer_agent.tool_runtime.registry import ToolDefinition, ToolRegistry
from customer_agent.tool_runtime.runtime import ToolRuntime
from customer_agent.tool_runtime.schemas import ToolCallRequest


def test_tool_runtime_executes_registered_read_handler() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="get_order",
            risk_level=ToolRiskLevel.READ,
            required_args={"order_id"},
            requires_user_confirmation=False,
            requires_human_approval=False,
            handler=lambda args: {"order_id": args["order_id"], "amount": 328.6},
        )
    )

    result = ToolRuntime(registry).run(
        ToolCallRequest(
            trace_id="trace_1",
            intent=Intent.REFUND_REQUEST,
            tool_name="get_order",
            args={"order_id": "ORD-20260624-1832"},
            allowed_tools={"get_order"},
        )
    )

    assert result.status == "success"
    assert result.result == {"order_id": "ORD-20260624-1832", "amount": 328.6}

def test_tool_runtime_executes_high_risk_handler_only_after_approval() -> None:
    from customer_agent.domain.enums import ApprovalStatus
    from customer_agent.tools.write_tools import build_write_tool_registry

    request = ToolCallRequest(
        trace_id="trace_1",
        intent=Intent.REFUND_REQUEST,
        tool_name="execute_refund",
        args={"order_id": "ORD-20260623-0917", "amount": 1269},
        allowed_tools={"execute_refund"},
    )

    blocked = ToolRuntime(build_write_tool_registry()).run(request)
    approved = ToolRuntime(build_write_tool_registry()).run(
        request.model_copy(update={"approval_status": ApprovalStatus.APPROVAL_APPROVED})
    )

    assert blocked.status == "blocked"
    assert blocked.block_reason == "approval_required"
    assert approved.status == "success"
    assert approved.result["order_id"] == "ORD-20260623-0917"
    assert approved.result["amount"] == 1269