import pytest
from httpx import ASGITransport, AsyncClient

from customer_agent.main import create_app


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