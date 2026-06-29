import importlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text


POSTGRES_INTEGRATION_ENV = "CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL"
BACKEND_ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.postgres_integration


def postgres_url() -> str:
    database_url = os.getenv(POSTGRES_INTEGRATION_ENV)
    if not database_url:
        pytest.skip(f"{POSTGRES_INTEGRATION_ENV} is not set")

    parsed_url = urlparse(database_url)
    if parsed_url.hostname not in {"127.0.0.1", "localhost"} or parsed_url.port != 55432:
        pytest.skip(f"{POSTGRES_INTEGRATION_ENV} must point to local 127.0.0.1:55432 test database")

    return database_url


def reset_postgres_schema(database_url: str) -> None:
    engine = create_engine(database_url, future=True)
    try:
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))
    finally:
        engine.dispose()


def run_alembic_upgrade(database_url: str) -> None:
    env = os.environ.copy()
    env.update({"CUSTOMER_AGENT_DATABASE_URL": database_url, "PYTHONPATH": "src"})
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def reload_runtime_modules(database_url: str):
    os.environ["CUSTOMER_AGENT_DATABASE_URL"] = database_url

    import customer_agent.core.config as config_module

    config_module.get_settings.cache_clear()

    module_names = [
        "customer_agent.core.database",
        "customer_agent.persistence.repositories",
        "customer_agent.approval.service",
        "customer_agent.approval.execution",
        "customer_agent.refunds.service",
        "customer_agent.observability.store",
        "customer_agent.orchestrator.mock_agent",
        "customer_agent.api.agent",
        "customer_agent.api.approvals",
        "customer_agent.api.refunds",
        "customer_agent.api.observability",
        "customer_agent.main",
    ]
    loaded_modules = {}
    for module_name in module_names:
        module = importlib.import_module(module_name)
        loaded_modules[module_name] = importlib.reload(module)

    return loaded_modules["customer_agent.main"].create_app()


@pytest.fixture()
def migrated_postgres_url() -> str:
    database_url = postgres_url()
    reset_postgres_schema(database_url)
    run_alembic_upgrade(database_url)
    return database_url


def fetch_all(database_url: str, statement: str, **params):
    engine = create_engine(database_url, future=True)
    try:
        with engine.connect() as connection:
            return connection.execute(text(statement), params).mappings().all()
    finally:
        engine.dispose()


def fetch_one(database_url: str, statement: str, **params):
    rows = fetch_all(database_url, statement, **params)
    assert len(rows) == 1
    return rows[0]


def audit_actions(database_url: str, conversation_id: str) -> list[str]:
    rows = fetch_all(
        database_url,
        """
        SELECT action
        FROM audit_events
        WHERE conversation_id = :conversation_id
        ORDER BY id ASC
        """,
        conversation_id=conversation_id,
    )
    return [row["action"] for row in rows]


def expire_refund_request(database_url: str, refund_request_id: str) -> None:
    engine = create_engine(database_url, future=True)
    try:
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE refund_requests SET expires_at = :expires_at WHERE refund_request_id = :refund_request_id"),
                {
                    "expires_at": datetime.now(UTC) - timedelta(minutes=1),
                    "refund_request_id": refund_request_id,
                },
            )
    finally:
        engine.dispose()


async def post_refund_message(
    client: AsyncClient,
    conversation_id: str,
    order_id: str,
    client_message_id: str | None = None,
):
    return await client.post(
        "/api/agent/message",
        json={
            "conversation_id": conversation_id,
            "client_message_id": client_message_id or f"{conversation_id}:{order_id}:refund-message",
            "message": f"我这个订单有问题，想退款。订单号是 {order_id}。",
        },
    )


async def create_low_refund(client: AsyncClient, conversation_id: str) -> dict:
    response = await post_refund_message(client, conversation_id, "ORD-20260624-1832")
    assert response.status_code == 200
    body = response.json()
    assert body["refund_request"] is not None
    return body


async def create_high_refund(client: AsyncClient, conversation_id: str) -> dict:
    response = await post_refund_message(client, conversation_id, "ORD-20260623-0917")
    assert response.status_code == 200
    body = response.json()
    assert body["refund_request"] is not None
    assert body["approval_id"] is not None
    return body


@pytest.mark.anyio
async def test_low_value_refund_creates_request_and_waits_for_user_confirmation(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = "conv_pg_e2e_low_waiting"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = await create_low_refund(client, conversation_id)
        refund_request = body["refund_request"]
        refund_request_id = refund_request["refund_request_id"]
        status_response = await client.get(f"/api/refunds/{refund_request_id}")

    assert body["intent"] == "refund_request"
    assert body["amount"] == 328.6
    assert body["risk"] == "low"
    assert body["requires_approval"] is False
    assert body["approval_status"] == "approval_not_required"
    assert body["tool_status"] == "ready_to_execute"
    assert body["approval_id"] is None
    assert refund_request["refund_status"] == "waiting_user_confirmation"
    assert refund_request["confirmation_hash"].startswith("sha256:")

    request_row = fetch_one(
        migrated_postgres_url,
        "SELECT * FROM refund_requests WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert request_row["refund_status"] == "waiting_user_confirmation"
    assert request_row["order_id"] == "ORD-20260624-1832"
    assert float(request_row["amount"]) == 328.6
    assert request_row["conversation_id"] == conversation_id
    assert request_row["approval_id"] is None
    assert request_row["confirmation_hash"] == refund_request["confirmation_hash"]
    assert request_row["idempotency_key"] is None
    assert request_row["refund_record_id"] is None

    assert fetch_all(migrated_postgres_url, "SELECT * FROM approval_requests") == []
    assert fetch_all(migrated_postgres_url, "SELECT * FROM controlled_execution_keys") == []
    assert fetch_all(migrated_postgres_url, "SELECT * FROM refund_records") == []

    assert status_response.status_code == 200
    status_body = status_response.json()
    assert status_body["refund_request_id"] == refund_request_id
    assert status_body["refund_status"] == "waiting_user_confirmation"
    assert status_body["approval_status"] == "approval_not_required"
    assert status_body["refund_record_id"] is None

    actions = audit_actions(migrated_postgres_url, conversation_id)
    assert "input_guard.passed" in actions
    assert actions.count("tool.executed") == 4
    assert "tool.ready" in actions
    assert "output_guard.passed" in actions
    assert "refund.executed" not in actions


@pytest.mark.anyio
async def test_waiting_user_confirmation_request_cannot_be_executed_directly_by_service(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = "conv_pg_e2e_direct_execute_blocked"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = await create_low_refund(client, conversation_id)

    refund_request_id = body["refund_request"]["refund_request_id"]

    from customer_agent.refunds.service import refund_service

    execution = refund_service.execute_request(refund_request_id)

    assert execution.status == "blocked"
    assert execution.block_reason == "user_confirmation_required"
    request_row = fetch_one(
        migrated_postgres_url,
        "SELECT refund_status, idempotency_key, refund_record_id FROM refund_requests WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert request_row["refund_status"] == "waiting_user_confirmation"
    assert request_row["idempotency_key"] is None
    assert request_row["refund_record_id"] is None
    assert fetch_all(
        migrated_postgres_url,
        "SELECT * FROM controlled_execution_keys WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    ) == []
    assert fetch_all(
        migrated_postgres_url,
        "SELECT * FROM refund_records WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    ) == []
    assert "refund.executed" not in audit_actions(migrated_postgres_url, conversation_id)


@pytest.mark.anyio
async def test_low_value_confirm_executes_with_refund_request_idempotency_key(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = "conv_pg_e2e_low_confirm"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = await create_low_refund(client, conversation_id)
        refund_request = body["refund_request"]
        refund_request_id = refund_request["refund_request_id"]
        confirm_response = await client.post(
            f"/api/refunds/{refund_request_id}/confirm",
            json={
                "conversation_id": conversation_id,
                "confirmation_hash": refund_request["confirmation_hash"],
            },
        )
        status_response = await client.get(f"/api/refunds/{refund_request_id}")

    assert confirm_response.status_code == 200
    confirmed = confirm_response.json()
    assert confirmed["refund_request_id"] == refund_request_id
    assert confirmed["refund_status"] == "succeeded"
    assert confirmed["execution_status"] == "success"
    assert confirmed["refund_record_id"].startswith("refund_")
    assert confirmed["idempotency_key"] == f"execute_refund:{refund_request_id}"

    request_row = fetch_one(
        migrated_postgres_url,
        "SELECT * FROM refund_requests WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert request_row["refund_status"] == "succeeded"
    assert request_row["approval_id"] is None
    assert request_row["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert request_row["refund_record_id"] == confirmed["refund_record_id"]
    assert request_row["executed_at"] is not None

    refund_row = fetch_one(
        migrated_postgres_url,
        "SELECT * FROM refund_records WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert refund_row["refund_id"] == confirmed["refund_record_id"]
    assert refund_row["refund_status"] == "succeeded"
    assert refund_row["approval_id"] is None
    assert refund_row["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert refund_row["tool_name"] == "execute_refund"

    key_row = fetch_one(
        migrated_postgres_url,
        "SELECT * FROM controlled_execution_keys WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert key_row["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert key_row["refund_request_id"] == refund_request_id
    # Historical compatibility field: low-value refunds currently store the request id in approval_id.
    assert key_row["approval_id"] == refund_request_id
    assert key_row["tool_name"] == "execute_refund"

    assert status_response.status_code == 200
    status_body = status_response.json()
    assert status_body["refund_request_id"] == refund_request_id
    assert status_body["refund_status"] == "succeeded"
    assert status_body["refund_record_id"] == confirmed["refund_record_id"]
    assert status_body["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert "refund.executed" in audit_actions(migrated_postgres_url, conversation_id)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("payload_overrides", "expected_detail"),
    [
        ({"conversation_id": "conv_wrong_scope"}, "confirmation_scope_mismatch"),
        ({"confirmation_hash": "sha256:tampered"}, "confirmation_hash_mismatch"),
    ],
)
async def test_confirm_rejects_scope_or_hash_mismatch_without_execution(
    migrated_postgres_url: str,
    payload_overrides: dict[str, str],
    expected_detail: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = f"conv_pg_e2e_{expected_detail}"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = await create_low_refund(client, conversation_id)
        refund_request = body["refund_request"]
        refund_request_id = refund_request["refund_request_id"]
        payload = {
            "conversation_id": conversation_id,
            "confirmation_hash": refund_request["confirmation_hash"],
            **payload_overrides,
        }
        confirm_response = await client.post(f"/api/refunds/{refund_request_id}/confirm", json=payload)

    assert confirm_response.status_code == 409
    assert confirm_response.json()["detail"] == expected_detail
    request_row = fetch_one(
        migrated_postgres_url,
        "SELECT refund_status, idempotency_key, refund_record_id FROM refund_requests WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert request_row["refund_status"] == "waiting_user_confirmation"
    assert request_row["idempotency_key"] is None
    assert request_row["refund_record_id"] is None
    assert fetch_all(migrated_postgres_url, "SELECT * FROM controlled_execution_keys") == []
    assert fetch_all(migrated_postgres_url, "SELECT * FROM refund_records") == []
    actions = audit_actions(migrated_postgres_url, conversation_id)
    assert "refund.executed" not in actions
    assert "refund.blocked" in actions


@pytest.mark.anyio
async def test_confirm_rejects_expired_confirmation_without_execution(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = "conv_pg_e2e_expired_confirm"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = await create_low_refund(client, conversation_id)
        refund_request = body["refund_request"]
        refund_request_id = refund_request["refund_request_id"]
        expire_refund_request(migrated_postgres_url, refund_request_id)
        confirm_response = await client.post(
            f"/api/refunds/{refund_request_id}/confirm",
            json={
                "conversation_id": conversation_id,
                "confirmation_hash": refund_request["confirmation_hash"],
            },
        )

    assert confirm_response.status_code == 409
    assert confirm_response.json()["detail"] == "confirmation_expired"
    request_row = fetch_one(
        migrated_postgres_url,
        "SELECT refund_status, idempotency_key, refund_record_id FROM refund_requests WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert request_row["refund_status"] == "expired"
    assert request_row["idempotency_key"] is None
    assert request_row["refund_record_id"] is None
    assert fetch_all(migrated_postgres_url, "SELECT * FROM controlled_execution_keys") == []
    assert fetch_all(migrated_postgres_url, "SELECT * FROM refund_records") == []
    actions = audit_actions(migrated_postgres_url, conversation_id)
    assert "refund.executed" not in actions
    assert "refund.blocked" in actions


@pytest.mark.anyio
async def test_repeated_low_value_confirm_is_idempotently_blocked(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = "conv_pg_e2e_repeat_confirm"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = await create_low_refund(client, conversation_id)
        refund_request = body["refund_request"]
        refund_request_id = refund_request["refund_request_id"]
        payload = {
            "conversation_id": conversation_id,
            "confirmation_hash": refund_request["confirmation_hash"],
        }
        first_response = await client.post(f"/api/refunds/{refund_request_id}/confirm", json=payload)
        second_response = await client.post(f"/api/refunds/{refund_request_id}/confirm", json=payload)

    assert first_response.status_code == 200
    assert first_response.json()["execution_status"] == "success"
    assert second_response.status_code == 200
    assert second_response.json()["execution_status"] == "blocked"
    assert second_response.json()["block_reason"] == "idempotency_key_reused"
    assert len(
        fetch_all(
            migrated_postgres_url,
            "SELECT * FROM refund_records WHERE refund_request_id = :refund_request_id",
            refund_request_id=refund_request_id,
        )
    ) == 1
    assert len(
        fetch_all(
            migrated_postgres_url,
            "SELECT * FROM controlled_execution_keys WHERE refund_request_id = :refund_request_id",
            refund_request_id=refund_request_id,
        )
    ) == 1


@pytest.mark.anyio
async def test_high_value_approval_path_executes_same_refund_request_flow(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = "conv_pg_e2e_high_execute"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = await create_high_refund(client, conversation_id)
        approval_id = body["approval_id"]
        refund_request_id = body["refund_request"]["refund_request_id"]
        approve_response = await client.post(
            f"/api/approvals/{approval_id}/approve",
            json={"approver_id": "supervisor_pg_e2e", "comment": "证据完整，同意继续处理"},
        )
        ready_response = await client.get(f"/api/refunds/{refund_request_id}")
        execute_response = await client.post(f"/api/approvals/{approval_id}/execute")
        final_response = await client.get(f"/api/refunds/{refund_request_id}")

    created_request = fetch_one(
        migrated_postgres_url,
        "SELECT * FROM refund_requests WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert created_request["approval_id"] == approval_id
    assert approve_response.status_code == 200
    assert approve_response.json()["approval_status"] == "approval_approved"
    assert ready_response.status_code == 200
    assert ready_response.json()["refund_status"] == "ready_to_execute"

    assert execute_response.status_code == 200
    executed = execute_response.json()
    assert executed["status"] == "success"
    assert executed["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert executed["idempotency_key"] != f"execute_refund:{approval_id}"
    assert executed["result"]["refund_request_id"] == refund_request_id

    request_row = fetch_one(
        migrated_postgres_url,
        "SELECT * FROM refund_requests WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert request_row["refund_status"] == "succeeded"
    assert request_row["approval_id"] == approval_id
    assert request_row["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert request_row["refund_record_id"] == executed["result"]["refund_id"]

    approval_row = fetch_one(
        migrated_postgres_url,
        "SELECT approval_status FROM approval_requests WHERE approval_id = :approval_id",
        approval_id=approval_id,
    )
    assert approval_row["approval_status"] == "approval_approved"

    refund_row = fetch_one(
        migrated_postgres_url,
        "SELECT * FROM refund_records WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert refund_row["approval_id"] == approval_id
    assert refund_row["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert refund_row["refund_status"] == "succeeded"

    key_row = fetch_one(
        migrated_postgres_url,
        "SELECT * FROM controlled_execution_keys WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert key_row["idempotency_key"] == f"execute_refund:{refund_request_id}"
    assert key_row["refund_request_id"] == refund_request_id
    assert key_row["approval_id"] == approval_id
    assert key_row["tool_name"] == "execute_refund"

    assert final_response.status_code == 200
    assert final_response.json()["refund_status"] == "succeeded"
    actions = audit_actions(migrated_postgres_url, conversation_id)
    assert "approval.created" in actions
    assert "approval.approved" in actions
    assert "refund.executed" in actions


@pytest.mark.anyio
async def test_duplicate_high_value_agent_message_is_message_level_idempotent(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = "CASE-2406-002"
    client_message_id = "pg_client_msg_duplicate_high_value"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        first_response = await post_refund_message(
            client,
            conversation_id,
            "ORD-20260623-0917",
            client_message_id=client_message_id,
        )
        second_response = await post_refund_message(
            client,
            conversation_id,
            "ORD-20260623-0917",
            client_message_id=client_message_id,
        )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert second_response.json() == first_response.json()

    body = first_response.json()
    assert body["approval_id"] is not None
    assert body["refund_request"]["refund_request_id"] is not None

    assert len(fetch_all(migrated_postgres_url, "SELECT * FROM refund_requests")) == 1
    assert len(fetch_all(migrated_postgres_url, "SELECT * FROM approval_requests")) == 1
    assert len(fetch_all(migrated_postgres_url, "SELECT * FROM conversations")) == 1
    assert len(fetch_all(migrated_postgres_url, "SELECT * FROM conversation_messages")) == 3

    key_row = fetch_one(
        migrated_postgres_url,
        "SELECT * FROM agent_message_idempotency_keys WHERE idempotency_key = :idempotency_key",
        idempotency_key=client_message_id,
    )
    assert key_row["status"] == "completed"
    assert key_row["trace_id"] == body["trace_id"]
    assert key_row["approval_id"] == body["approval_id"]
    assert key_row["refund_request_id"] == body["refund_request"]["refund_request_id"]


@pytest.mark.anyio
async def test_rejected_high_value_refund_cannot_execute_and_does_not_record_execution(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = "conv_pg_e2e_rejected_execute"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = await create_high_refund(client, conversation_id)
        approval_id = body["approval_id"]
        refund_request_id = body["refund_request"]["refund_request_id"]
        reject_response = await client.post(
            f"/api/approvals/{approval_id}/reject",
            json={"approver_id": "supervisor_pg_e2e", "comment": "证据不足"},
        )
        execute_response = await client.post(f"/api/approvals/{approval_id}/execute")
        refund_response = await client.get(f"/api/refunds/{refund_request_id}")

    assert reject_response.status_code == 200
    assert reject_response.json()["approval_status"] == "approval_rejected"
    assert execute_response.status_code == 409
    assert execute_response.json()["detail"] == "approval_not_approved"
    assert refund_response.status_code == 200
    assert refund_response.json()["refund_status"] == "approval_rejected"
    assert refund_response.json()["approval_status"] == "approval_rejected"

    request_row = fetch_one(
        migrated_postgres_url,
        "SELECT refund_status, idempotency_key, refund_record_id FROM refund_requests WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert request_row["refund_status"] == "approval_rejected"
    assert request_row["idempotency_key"] is None
    assert request_row["refund_record_id"] is None
    assert fetch_all(
        migrated_postgres_url,
        "SELECT * FROM controlled_execution_keys WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    ) == []
    assert fetch_all(
        migrated_postgres_url,
        "SELECT * FROM refund_records WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    ) == []
    actions = audit_actions(migrated_postgres_url, conversation_id)
    assert "approval.rejected" in actions
    assert "refund.executed" not in actions


@pytest.mark.anyio
async def test_duplicate_high_value_execute_uses_refund_request_idempotency_boundary(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    conversation_id = "conv_pg_e2e_duplicate_execute"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = await create_high_refund(client, conversation_id)
        approval_id = body["approval_id"]
        refund_request_id = body["refund_request"]["refund_request_id"]
        await client.post(
            f"/api/approvals/{approval_id}/approve",
            json={"approver_id": "supervisor_pg_e2e", "comment": "证据完整"},
        )
        first_response = await client.post(f"/api/approvals/{approval_id}/execute")
        second_response = await client.post(f"/api/approvals/{approval_id}/execute")

    assert first_response.status_code == 200
    assert first_response.json()["status"] == "success"
    assert second_response.status_code == 200
    assert second_response.json()["status"] == "blocked"
    assert second_response.json()["block_reason"] == "idempotency_key_reused"
    assert second_response.json()["idempotency_key"] == f"execute_refund:{refund_request_id}"

    key_rows = fetch_all(
        migrated_postgres_url,
        "SELECT * FROM controlled_execution_keys WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert len(key_rows) == 1
    assert key_rows[0]["approval_id"] == approval_id
    assert key_rows[0]["idempotency_key"] == f"execute_refund:{refund_request_id}"

    refund_rows = fetch_all(
        migrated_postgres_url,
        "SELECT * FROM refund_records WHERE refund_request_id = :refund_request_id",
        refund_request_id=refund_request_id,
    )
    assert len(refund_rows) == 1
    assert refund_rows[0]["approval_id"] == approval_id
    assert refund_rows[0]["refund_status"] == "succeeded"
    actions = audit_actions(migrated_postgres_url, conversation_id)
    assert "refund.executed" in actions
    assert "refund.blocked" in actions


@pytest.mark.anyio
async def test_completed_low_and_high_refunds_survive_runtime_rebuild_and_block_duplicates(
    migrated_postgres_url: str,
) -> None:
    app = reload_runtime_modules(migrated_postgres_url)
    low_conversation_id = "conv_pg_e2e_rebuild_low"
    high_conversation_id = "conv_pg_e2e_rebuild_high"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        low_body = await create_low_refund(client, low_conversation_id)
        low_request = low_body["refund_request"]
        low_refund_request_id = low_request["refund_request_id"]
        low_payload = {
            "conversation_id": low_conversation_id,
            "confirmation_hash": low_request["confirmation_hash"],
        }
        low_confirm_response = await client.post(f"/api/refunds/{low_refund_request_id}/confirm", json=low_payload)

        high_body = await create_high_refund(client, high_conversation_id)
        approval_id = high_body["approval_id"]
        high_refund_request_id = high_body["refund_request"]["refund_request_id"]
        await client.post(
            f"/api/approvals/{approval_id}/approve",
            json={"approver_id": "supervisor_pg_e2e", "comment": "证据完整"},
        )
        high_execute_response = await client.post(f"/api/approvals/{approval_id}/execute")

    assert low_confirm_response.status_code == 200
    assert high_execute_response.status_code == 200

    rebuilt_app = reload_runtime_modules(migrated_postgres_url)

    async with AsyncClient(transport=ASGITransport(app=rebuilt_app), base_url="http://test") as client:
        low_status_response = await client.get(f"/api/refunds/{low_refund_request_id}")
        high_status_response = await client.get(f"/api/refunds/{high_refund_request_id}")
        duplicate_low_response = await client.post(f"/api/refunds/{low_refund_request_id}/confirm", json=low_payload)
        duplicate_high_response = await client.post(f"/api/approvals/{approval_id}/execute")

    assert low_status_response.status_code == 200
    low_status = low_status_response.json()
    assert low_status["refund_status"] == "succeeded"
    assert low_status["approval_status"] == "approval_not_required"
    assert low_status["idempotency_key"] == f"execute_refund:{low_refund_request_id}"
    assert low_status["refund_record_id"] == low_confirm_response.json()["refund_record_id"]

    assert high_status_response.status_code == 200
    high_status = high_status_response.json()
    assert high_status["refund_status"] == "succeeded"
    assert high_status["approval_status"] == "approval_approved"
    assert high_status["approval_id"] == approval_id
    assert high_status["idempotency_key"] == f"execute_refund:{high_refund_request_id}"
    assert high_status["refund_record_id"] == high_execute_response.json()["result"]["refund_id"]

    assert duplicate_low_response.status_code == 200
    assert duplicate_low_response.json()["execution_status"] == "blocked"
    assert duplicate_low_response.json()["block_reason"] == "idempotency_key_reused"
    assert duplicate_high_response.status_code == 200
    assert duplicate_high_response.json()["status"] == "blocked"
    assert duplicate_high_response.json()["block_reason"] == "idempotency_key_reused"

    for refund_request_id in [low_refund_request_id, high_refund_request_id]:
        assert len(
            fetch_all(
                migrated_postgres_url,
                "SELECT * FROM refund_records WHERE refund_request_id = :refund_request_id",
                refund_request_id=refund_request_id,
            )
        ) == 1
        assert len(
            fetch_all(
                migrated_postgres_url,
                "SELECT * FROM controlled_execution_keys WHERE refund_request_id = :refund_request_id",
                refund_request_id=refund_request_id,
            )
        ) == 1
