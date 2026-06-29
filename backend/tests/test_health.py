import asyncio

import httpx

from customer_agent.main import create_app


def request_health() -> httpx.Response:
    async def send_request() -> httpx.Response:
        transport = httpx.ASGITransport(app=create_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.get("/api/health")

    return asyncio.run(send_request())


def test_health_endpoint_returns_database_status() -> None:
    response = request_health()

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "ecommerce-customer-agent"
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert body["database"]["status"] == "ok"


def test_health_endpoint_exposes_database_status_shape() -> None:
    body = request_health().json()

    assert set(body["database"].keys()) == {"status"}


def test_create_app_initializes_local_database_at_startup(monkeypatch) -> None:
    calls: list[str] = []

    monkeypatch.setattr("customer_agent.main.initialize_local_database_if_needed", lambda: calls.append("called"))

    create_app()

    assert calls == ["called"]


def test_create_app_checks_database_schema_readiness(monkeypatch) -> None:
    calls: list[str] = []

    monkeypatch.setattr("customer_agent.main.initialize_local_database_if_needed", lambda: None)
    monkeypatch.setattr("customer_agent.main.ensure_database_schema_ready", lambda: calls.append("called"))

    create_app()

    assert calls == ["called"]
