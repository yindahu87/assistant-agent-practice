import pytest
from httpx import ASGITransport, AsyncClient

from customer_agent.approval.service import approval_service
from customer_agent.cases import service as case_service
from customer_agent.main import create_app
from customer_agent.observability.store import observability_store


@pytest.fixture(autouse=True)
def clear_case_api_state() -> None:
    case_service.conversation_repository.clear()
    approval_service.clear()
    observability_store.clear()


@pytest.mark.anyio
async def test_cases_api_returns_queue_summaries() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/cases")

    assert response.status_code == 200
    body = response.json()
    assert len(body["cases"]) == 3
    assert body["cases"][0]["case_id"] == "CASE-2406-001"
    assert body["cases"][1]["order_id"] == "ORD-20260623-0917"
    assert body["cases"][1]["risk"] == "high"


@pytest.mark.anyio
async def test_cases_api_returns_case_snapshot_from_backend_agent_state() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/cases/CASE-2406-002")

    assert response.status_code == 200
    body = response.json()
    assert body["case"]["case_id"] == "CASE-2406-002"
    assert body["case"]["order_id"] == "ORD-20260623-0917"
    assert body["last_turn"]["order_id"] == "ORD-20260623-0917"
    assert body["last_turn"]["amount"] == 1269
    assert body["last_turn"]["approval_status"] == "approval_pending"
    assert body["last_turn"]["approval_id"].startswith("approval_")
    assert body["messages"][0]["role"] == "客户"
    assert body["messages"][1]["role"] == "Agent"
    assert body["observability"]["trace_id"] == body["last_turn"]["trace_id"]
    assert any(event["action"] == "approval.created" for event in body["observability"]["audit_events"])


@pytest.mark.anyio
async def test_cases_api_returns_404_for_unknown_case() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/cases/CASE-NOT-FOUND")

    assert response.status_code == 404
    assert response.json()["detail"] == "case_not_found"

@pytest.mark.anyio
async def test_case_snapshot_keeps_real_user_message_after_agent_turn() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/agent/message",
            json={
                "conversation_id": "CASE-2406-002",
                "client_message_id": "msg_case_real_message",
                "message": "real customer question for ORD-20260623-0917",
            },
        )
        snapshot_response = await client.get("/api/cases/CASE-2406-002")

    assert snapshot_response.status_code == 200
    messages = snapshot_response.json()["messages"]
    assert any(message["text"] == "real customer question for ORD-20260623-0917" for message in messages)
    assert snapshot_response.json()["last_turn"]["order_id"] == "ORD-20260623-0917"


@pytest.mark.anyio
async def test_case_snapshot_recovers_real_message_from_database_after_service_reload() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/agent/message",
            json={
                "conversation_id": "CASE-2406-002",
                "client_message_id": "msg_case_reload",
                "message": "persist this real customer question for ORD-20260623-0917",
            },
        )

    if hasattr(case_service, "_CASE_STATES"):
        case_service._CASE_STATES.clear()

    second_transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=second_transport, base_url="http://test") as client:
        snapshot_response = await client.get("/api/cases/CASE-2406-002")

    assert snapshot_response.status_code == 200
    body = snapshot_response.json()
    assert any(
        message["text"] == "persist this real customer question for ORD-20260623-0917"
        for message in body["messages"]
    )
    assert body["last_turn"]["order_id"] == "ORD-20260623-0917"


@pytest.mark.anyio
async def test_case_snapshot_does_not_regenerate_approval_on_refresh() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/agent/message",
            json={
                "conversation_id": "CASE-2406-002",
                "client_message_id": "msg_case_no_regenerate",
                "message": "I want refund for ORD-20260623-0917",
            },
        )
        first_response = await client.get("/api/cases/CASE-2406-002")
        approval_id = first_response.json()["last_turn"]["approval_id"]
        second_response = await client.get("/api/cases/CASE-2406-002")

    assert second_response.status_code == 200
    assert second_response.json()["last_turn"]["approval_id"] == approval_id


@pytest.mark.anyio
async def test_case_snapshot_refreshes_approval_status_after_decision() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/agent/message",
            json={
                "conversation_id": "CASE-2406-002",
                "client_message_id": "msg_case_refresh_status",
                "message": "I want refund for ORD-20260623-0917",
            },
        )
        first_response = await client.get("/api/cases/CASE-2406-002")
        approval_id = first_response.json()["last_turn"]["approval_id"]
        await client.post(
            f"/api/approvals/{approval_id}/approve",
            json={"approver_id": "supervisor_1", "comment": "approved in test"},
        )
        snapshot_response = await client.get("/api/cases/CASE-2406-002")

    assert snapshot_response.status_code == 200
    assert snapshot_response.json()["last_turn"]["approval_id"] == approval_id
    assert snapshot_response.json()["last_turn"]["approval_status"] == "approval_approved"
    assert snapshot_response.json()["last_turn"]["tool_status"] == "ready_to_execute"
