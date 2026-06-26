import pytest
from httpx import ASGITransport, AsyncClient

from customer_agent.main import create_app


@pytest.mark.anyio
async def test_production_readiness_api_lists_reserved_integration_points() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/production-readiness")

    assert response.status_code == 200
    body = response.json()
    assert body["environment"] == "test"

    items = {item["key"]: item for item in body["items"]}
    assert set(items) == {
        "postgresql",
        "pgvector",
        "redis",
        "queue",
        "document_parser",
        "llm_provider",
        "business_adapters",
        "observability_exporters",
    }

    for item in items.values():
        assert item["status"] in {"reserved", "mocked"}
        assert item["current_mode"]
        assert item["target"]
        assert item["boundary"]
        assert item["risk"]

    assert items["postgresql"]["current_mode"] == "sqlite_or_in_memory"
    assert "repository/service" in items["postgresql"]["boundary"]
    assert items["llm_provider"]["current_mode"] == "mock_agent"
    assert "Tool Runtime" in items["business_adapters"]["boundary"]
