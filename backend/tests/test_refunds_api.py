from datetime import UTC, datetime
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from customer_agent.core.database import SessionLocal
from customer_agent.domain.enums import RefundStatus
from customer_agent.main import create_app
from customer_agent.persistence.repositories import RefundRepository
from customer_agent.refunds.schemas import RefundRecordCreate


@pytest.mark.anyio
async def test_get_refund_by_id_returns_persisted_refund_record() -> None:
    executed_at = datetime.now(UTC)
    RefundRepository(SessionLocal).save(
        RefundRecordCreate(
            refund_id="refund_api_1",
            refund_status=RefundStatus.SUCCEEDED,
            order_id="ORD-20260623-0917",
            amount=Decimal("1269.00"),
            currency="CNY",
            conversation_id="conv_refund_api",
            trace_id="trace_refund_api",
            approval_id="approval_api_1",
            idempotency_key="execute_refund:approval_api_1",
            tool_name="execute_refund",
            provider_refund_id=None,
            failure_reason=None,
            executed_at=executed_at,
        )
    )

    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        response = await client.get("/api/refunds/refund_api_1")

    assert response.status_code == 200
    body = response.json()
    assert body["refund_id"] == "refund_api_1"
    assert body["refund_status"] == "succeeded"
    assert body["order_id"] == "ORD-20260623-0917"
    assert body["amount"] == 1269.0
    assert body["currency"] == "CNY"
    assert body["conversation_id"] == "conv_refund_api"
    assert body["trace_id"] == "trace_refund_api"
    assert body["approval_id"] == "approval_api_1"
    assert body["idempotency_key"] == "execute_refund:approval_api_1"
    assert body["tool_name"] == "execute_refund"
    assert body["provider_refund_id"] is None
    assert body["failure_reason"] is None
    assert body["executed_at"] is not None


@pytest.mark.anyio
async def test_get_refund_by_id_returns_404_for_missing_refund() -> None:
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        response = await client.get("/api/refunds/refund_missing")

    assert response.status_code == 404
    assert response.json()["detail"] == "refund_not_found"
