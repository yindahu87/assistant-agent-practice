import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from customer_agent.core.database import SessionLocal
from customer_agent.main import create_app


@pytest.fixture(autouse=True)
def clear_message_idempotency_state() -> None:
    with SessionLocal() as session:
        for table_name in [
            "conversation_messages",
            "conversations",
            "agent_message_idempotency_keys",
            "approval_requests",
            "refund_requests",
            "audit_events",
            "metric_events",
        ]:
            session.execute(text(f"DELETE FROM {table_name}"))
        session.commit()


@pytest.mark.anyio
async def test_repeated_client_message_id_returns_original_agent_response() -> None:
    transport = ASGITransport(app=create_app())
    payload = {
        "conversation_id": "CASE-2406-002",
        "customer_id": "customer_1",
        "client_message_id": "client_msg_repeat_high",
        "message": "我这个订单有问题，想退款。订单号是 ORD-20260623-0917。",
    }

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        first_response = await client.post("/api/agent/message", json=payload)
        second_response = await client.post("/api/agent/message", json=payload)
        snapshot_response = await client.get("/api/cases/CASE-2406-002")

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert second_response.json() == first_response.json()
    assert second_response.json()["trace_id"] == first_response.json()["trace_id"]
    assert second_response.json()["approval_id"] == first_response.json()["approval_id"]
    assert (
        second_response.json()["refund_request"]["refund_request_id"]
        == first_response.json()["refund_request"]["refund_request_id"]
    )

    messages = snapshot_response.json()["messages"]
    assert len(messages) == 3
    assert [message["role"] for message in messages] == ["客户", "Agent", "系统"]


@pytest.mark.anyio
async def test_same_client_message_id_with_different_payload_returns_409() -> None:
    transport = ASGITransport(app=create_app())
    payload = {
        "conversation_id": "CASE-2406-001",
        "customer_id": "customer_1",
        "client_message_id": "client_msg_payload_mismatch",
        "message": "我这个订单有问题，想退款。订单号是 ORD-20260624-1832。",
    }

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        first_response = await client.post("/api/agent/message", json=payload)
        mismatch_response = await client.post(
            "/api/agent/message",
            json={**payload, "message": "同一个 key 但内容变了。订单号是 ORD-20260623-0917。"},
        )

    assert first_response.status_code == 200
    assert mismatch_response.status_code == 409
    assert mismatch_response.json()["detail"] == "idempotency_payload_mismatch"
