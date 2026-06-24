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