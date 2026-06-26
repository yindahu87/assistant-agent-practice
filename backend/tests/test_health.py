import asyncio

import httpx

from customer_agent.main import create_app


def test_health_endpoint_returns_database_status() -> None:
    async def request_health() -> httpx.Response:
        transport = httpx.ASGITransport(app=create_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.get("/api/health")

    response = asyncio.run(request_health())

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "ecommerce-customer-agent"
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert body["database"]["status"] == "ok"
