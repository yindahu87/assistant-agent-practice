import pytest
from httpx import ASGITransport, AsyncClient

from customer_agent.core.database import SessionLocal
from customer_agent.main import create_app
from customer_agent.persistence.repositories import ExecutionRepository, RefundRepository


@pytest.mark.anyio
async def test_low_value_refund_requires_user_confirmation_before_execution() -> None:
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        message_response = await client.post(
            "/api/agent/message",
                json={
                    "conversation_id": "conv_low_confirm",
                    "client_message_id": "msg_low_confirm",
                    "message": "订单 ORD-20260624-1832 有质量问题，我想退款",
                },
        )

        assert message_response.status_code == 200
        refund_request = message_response.json()["refund_request"]
        refund_request_id = refund_request["refund_request_id"]

        before_confirm = await client.get(f"/api/refunds/{refund_request_id}")
        confirm_response = await client.post(
            f"/api/refunds/{refund_request_id}/confirm",
            json={
                "conversation_id": "conv_low_confirm",
                "confirmation_hash": refund_request["confirmation_hash"],
            },
        )
        after_confirm = await client.get(f"/api/refunds/{refund_request_id}")

    assert before_confirm.status_code == 200
    assert before_confirm.json()["refund_status"] == "waiting_user_confirmation"
    assert before_confirm.json()["refund_record_id"] is None
    assert before_confirm.json()["confirmation_hash"] == refund_request["confirmation_hash"]

    assert confirm_response.status_code == 200
    confirmed = confirm_response.json()
    assert confirmed["refund_request_id"] == refund_request_id
    assert confirmed["refund_status"] == "succeeded"
    assert confirmed["execution_status"] == "success"
    assert confirmed["refund_record_id"].startswith("refund_")
    assert confirmed["idempotency_key"] == f"execute_refund:{refund_request_id}"

    assert after_confirm.status_code == 200
    assert after_confirm.json()["refund_status"] == "succeeded"
    assert after_confirm.json()["refund_record_id"] == confirmed["refund_record_id"]
    assert after_confirm.json()["confirmation_hash"] is None


@pytest.mark.anyio
async def test_refund_confirmation_rejects_tampered_confirmation_hash() -> None:
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        message_response = await client.post(
            "/api/agent/message",
                json={
                    "conversation_id": "conv_tampered_confirm",
                    "client_message_id": "msg_tampered_confirm",
                    "message": "订单 ORD-20260624-1832 有质量问题，我想退款",
                },
        )
        refund_request_id = message_response.json()["refund_request"]["refund_request_id"]

        confirm_response = await client.post(
            f"/api/refunds/{refund_request_id}/confirm",
            json={
                "conversation_id": "conv_tampered_confirm",
                "confirmation_hash": "sha256:tampered",
            },
        )

    assert confirm_response.status_code == 409
    assert confirm_response.json()["detail"] == "confirmation_hash_mismatch"


@pytest.mark.anyio
async def test_high_value_approval_execution_uses_refund_request_idempotency_key() -> None:
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        message_response = await client.post(
            "/api/agent/message",
                json={
                    "conversation_id": "conv_high_merge",
                    "client_message_id": "msg_high_merge",
                    "message": "订单 ORD-20260623-0917 有质量问题，我想退款",
                },
        )
        body = message_response.json()
        approval_id = body["approval_id"]
        refund_request_id = body["refund_request"]["refund_request_id"]
        assert body["refund_request"]["confirmation_hash"] is None
        waiting_response = await client.get(f"/api/refunds/{refund_request_id}")

        await client.post(
            f"/api/approvals/{approval_id}/approve",
            json={"approver_id": "supervisor_1", "comment": "证据完整，同意退款"},
        )
        execute_response = await client.post(f"/api/approvals/{approval_id}/execute")
        duplicate_response = await client.post(f"/api/approvals/{approval_id}/execute")
        refund_response = await client.get(f"/api/refunds/{refund_request_id}")

    assert execute_response.status_code == 200
    assert waiting_response.status_code == 200
    assert waiting_response.json()["refund_status"] == "waiting_approval"
    assert waiting_response.json()["confirmation_hash"] is None
    executed = execute_response.json()
    assert executed["status"] == "success"
    assert executed["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert executed["result"]["refund_request_id"] == refund_request_id

    assert duplicate_response.status_code == 200
    assert duplicate_response.json()["status"] == "blocked"
    assert duplicate_response.json()["block_reason"] == "idempotency_key_reused"

    assert refund_response.status_code == 200
    assert refund_response.json()["approval_status"] == "approval_approved"
    assert refund_response.json()["refund_status"] == "succeeded"
    assert refund_response.json()["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert refund_response.json()["confirmation_hash"] is None


@pytest.mark.anyio
async def test_rejected_approval_updates_refund_request_without_execution() -> None:
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        message_response = await client.post(
            "/api/agent/message",
                json={
                    "conversation_id": "conv_high_rejected",
                    "client_message_id": "msg_high_rejected",
                    "message": "订单 ORD-20260623-0917 有质量问题，我想退款",
                },
        )
        body = message_response.json()
        approval_id = body["approval_id"]
        refund_request_id = body["refund_request"]["refund_request_id"]

        reject_response = await client.post(
            f"/api/approvals/{approval_id}/reject",
            json={"approver_id": "supervisor_1", "comment": "证据不足"},
        )
        execute_response = await client.post(f"/api/approvals/{approval_id}/execute")
        refund_response = await client.get(f"/api/refunds/{refund_request_id}")

    assert reject_response.status_code == 200
    assert execute_response.status_code == 409
    assert execute_response.json()["detail"] == "approval_not_approved"
    assert refund_response.status_code == 200
    assert refund_response.json()["approval_status"] == "approval_rejected"
    assert refund_response.json()["refund_status"] == "approval_rejected"
    assert refund_response.json()["refund_record_id"] is None


@pytest.mark.anyio
async def test_low_value_repeated_confirmation_does_not_create_second_refund_record() -> None:
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        message_response = await client.post(
            "/api/agent/message",
                json={
                    "conversation_id": "conv_repeat_confirm",
                    "client_message_id": "msg_repeat_confirm",
                    "message": "订单 ORD-20260624-1832 有质量问题，我想退款",
                },
        )
        refund_request = message_response.json()["refund_request"]
        refund_request_id = refund_request["refund_request_id"]
        payload = {
            "conversation_id": "conv_repeat_confirm",
            "confirmation_hash": refund_request["confirmation_hash"],
        }

        first_response = await client.post(f"/api/refunds/{refund_request_id}/confirm", json=payload)
        second_response = await client.post(f"/api/refunds/{refund_request_id}/confirm", json=payload)

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert second_response.json()["execution_status"] == "blocked"
    assert second_response.json()["block_reason"] == "idempotency_key_reused"

    assert RefundRepository(SessionLocal).get_by_request_id(refund_request_id).refund_id == first_response.json()["refund_record_id"]
    assert not ExecutionRepository(SessionLocal).reserve_idempotency_key(
        idempotency_key=f"execute_refund:{refund_request_id}",
        approval_id=refund_request_id,
        tool_name="execute_refund",
        trace_id="trace_repeat_check",
    )
