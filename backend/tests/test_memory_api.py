import pytest
from httpx import ASGITransport, AsyncClient

from customer_agent.main import create_app


@pytest.mark.anyio
async def test_memory_write_decision_api_rejects_user_input_case_memory() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/memory/write-decisions",
            json={
                "source_type": "user_input",
                "requested_scope": "case",
                "content_masked": {"claim": "customer says they are VIP"},
                "trace_id": "trace_memory_1",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["allowed"] is False
    assert body["reason"] == "source_scope_not_allowed"
    assert body["trust_level"] == "low"
    assert body["allowed_scopes"] == ["ephemeral", "session"]


@pytest.mark.anyio
async def test_memory_write_decision_api_allows_human_approval_long_term_memory() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/memory/write-decisions",
            json={
                "source_type": "human_approval",
                "requested_scope": "long_term",
                "content_masked": {"approval_id": "approval_1", "decision": "approved"},
                "trace_id": "trace_memory_2",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["allowed"] is True
    assert body["reason"] == "allowed"
    assert body["trust_level"] == "high"
    assert "long_term" in body["allowed_scopes"]
