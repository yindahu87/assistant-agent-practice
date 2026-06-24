from datetime import UTC, datetime
from typing import Any

from customer_agent.domain.enums import ToolRiskLevel
from customer_agent.domain.ids import new_id
from customer_agent.tool_runtime.registry import ToolDefinition, ToolRegistry


def execute_refund(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "refund_id": new_id("refund"),
        "order_id": str(args["order_id"]),
        "amount": float(args["amount"]),
        "status": "refund_executed_mock",
        "executed_at": datetime.now(UTC).isoformat(),
    }


def build_write_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="execute_refund",
            risk_level=ToolRiskLevel.HIGH,
            required_args={"order_id", "amount"},
            requires_user_confirmation=False,
            requires_human_approval=True,
            handler=execute_refund,
        )
    )
    return registry