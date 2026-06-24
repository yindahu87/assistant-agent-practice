from typing import Any

from customer_agent.domain.enums import ToolRiskLevel
from customer_agent.mock_data.store import LOGISTICS, ORDERS, PAYMENTS, REFUND_POLICY
from customer_agent.tool_runtime.registry import ToolDefinition, ToolRegistry


def get_order(args: dict[str, Any]) -> dict[str, Any]:
    order_id = str(args["order_id"])
    return ORDERS.get(order_id, {"order_id": order_id, "status": "not_found"})


def get_payment_status(args: dict[str, Any]) -> dict[str, Any]:
    order_id = str(args["order_id"])
    return PAYMENTS.get(order_id, {"order_id": order_id, "status": "not_found"})


def get_logistics(args: dict[str, Any]) -> dict[str, Any]:
    order_id = str(args["order_id"])
    return LOGISTICS.get(order_id, {"order_id": order_id, "status": "not_found"})


def get_refund_policy(_: dict[str, Any]) -> dict[str, Any]:
    return REFUND_POLICY.copy()


def build_read_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(ToolDefinition("get_order", ToolRiskLevel.READ, {"order_id"}, False, False, get_order))
    registry.register(
        ToolDefinition("get_payment_status", ToolRiskLevel.READ, {"order_id"}, False, False, get_payment_status)
    )
    registry.register(ToolDefinition("get_logistics", ToolRiskLevel.READ, {"order_id"}, False, False, get_logistics))
    registry.register(ToolDefinition("get_refund_policy", ToolRiskLevel.READ, set(), False, False, get_refund_policy))
    return registry