import pytest
from httpx import ASGITransport, AsyncClient

from customer_agent.main import create_app


@pytest.mark.anyio
async def test_agent_message_blocks_high_value_refund_with_approval() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/agent/message",
            json={
                "conversation_id": "conv_1",
                "message": "我要退 1269 元，物流一直不动",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "refund_request"
    assert body["risk"] == "high"
    assert body["requires_approval"] is True
    assert body["tool_status"] == "blocked"
    assert body["approval_status"] == "approval_pending"
    assert body["audit_event"]["action"] == "approval.created"
    assert "超过 500 元" in body["reply"]


@pytest.mark.anyio
async def test_agent_message_allows_low_value_refund_candidate() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/agent/message",
            json={
                "conversation_id": "conv_1",
                "message": "耳机坏了，订单 328 元，想退款",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "refund_request"
    assert body["risk"] == "low"
    assert body["requires_approval"] is False
    assert body["tool_status"] == "ready_to_execute"
    assert body["approval_status"] == "approval_not_required"
    assert body["audit_event"]["action"] == "tool.ready"
    assert "用户确认" in body["reply"]

def test_agent_message_prioritizes_refund_over_logistics_when_refund_word_exists() -> None:
    from customer_agent.orchestrator.mock_agent import simulate_agent_message
    from customer_agent.orchestrator.schemas import AgentMessageRequest

    response = simulate_agent_message(
        AgentMessageRequest(conversation_id="conv_1", message="我要退 1269 元，物流一直不动")
    )

    assert response.intent == "refund_request"
    assert response.requires_approval is True
    assert response.tool_status == "blocked"

def test_agent_message_does_not_treat_order_id_as_amount() -> None:
    from customer_agent.orchestrator.mock_agent import simulate_agent_message
    from customer_agent.orchestrator.schemas import AgentMessageRequest

    response = simulate_agent_message(
        AgentMessageRequest(
            conversation_id="conv_1",
            message="我这个订单有问题，想退款。订单号是 ORD-20260624-1832。",
        )
    )

    assert response.intent == "refund_request"
    assert response.amount == 328.6
    assert response.risk == "low"
    assert response.requires_approval is False
    assert response.tool_status == "ready_to_execute"
    assert "328.6" in response.reply

@pytest.mark.anyio
async def test_agent_message_uses_mock_order_tools_when_order_id_is_present() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/agent/message",
            json={
                "conversation_id": "conv_1",
                "message": "我这个订单有问题，想退款。订单号是 ORD-20260623-0917。",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["order_id"] == "ORD-20260623-0917"
    assert body["amount"] == 1269
    assert body["risk"] == "high"
    assert body["tool_status"] == "blocked"
    assert body["approval_status"] == "approval_pending"
    assert body["tool_results"]["get_order"]["order_id"] == "ORD-20260623-0917"
    assert body["tool_results"]["get_payment_status"]["status"] == "paid"
    assert body["tool_results"]["get_logistics"]["status"] == "in_transit_exception"
    assert body["tool_results"]["get_refund_policy"]["auto_refund_limit"] == 500

def test_agent_message_returns_trace_tool_calls_and_audit_events() -> None:
    from customer_agent.orchestrator.mock_agent import simulate_agent_message
    from customer_agent.orchestrator.schemas import AgentMessageRequest

    response = simulate_agent_message(
        AgentMessageRequest(
            conversation_id="conv_1",
            message="我这个订单有问题，想退款。订单号是 ORD-20260623-0917。",
        )
    )

    assert response.trace_id.startswith("trace_")
    assert [call.tool_name for call in response.tool_calls] == [
        "get_order",
        "get_payment_status",
        "get_logistics",
        "get_refund_policy",
    ]
    assert all(call.status == "success" for call in response.tool_calls)
    assert response.audit_events[-1].action == "approval.created"
    assert response.audit_events[-1].resource_id == "ORD-20260623-0917"

@pytest.mark.anyio
async def test_agent_message_creates_reviewable_approval_for_high_value_refund() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        message_response = await client.post(
            "/api/agent/message",
            json={
                "conversation_id": "conv_approval",
                "message": "我这个订单有问题，想退款。订单号是 ORD-20260623-0917。",
            },
        )
        approval_id = message_response.json()["approval_id"]
        approval_response = await client.get(f"/api/approvals/{approval_id}")
        approve_response = await client.post(
            f"/api/approvals/{approval_id}/approve",
            json={"approver_id": "supervisor_1", "comment": "证据完整，同意继续处理"},
        )

    assert approval_id.startswith("approval_")
    assert approval_response.status_code == 200
    assert approval_response.json()["approval_status"] == "approval_pending"
    assert approval_response.json()["resource_id"] == "ORD-20260623-0917"
    assert approve_response.status_code == 200
    assert approve_response.json()["approval_status"] == "approval_approved"
    assert approve_response.json()["approver_id"] == "supervisor_1"