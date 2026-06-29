from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Engine

from customer_agent.core.database import create_engine_for_url, create_session_factory, initialize_database
from customer_agent.domain.enums import RefundStatus
from customer_agent.orchestrator.schemas import AgentMessageResponse
from customer_agent.persistence.repositories import ConversationRepository


def make_repository() -> tuple[ConversationRepository, Engine, Path]:
    database_path = Path(".pytest-conversations") / f"{uuid4().hex}.db"
    database_path.parent.mkdir(exist_ok=True)
    engine = create_engine_for_url(f"sqlite:///{database_path}")
    initialize_database(engine)
    return ConversationRepository(create_session_factory(engine)), engine, database_path


def make_response() -> AgentMessageResponse:
    return AgentMessageResponse(
        conversation_id="CASE-2406-002",
        trace_id="trace_1",
        reply="Agent visible reply",
        intent="refund_request",
        risk="high",
        amount=1269,
        order_id="ORD-20260623-0917",
        tool_results={"get_order": {"phone": "13800000000", "amount": 1269}},
        tool_calls=[],
        requires_approval=True,
        approval_status="approval_pending",
        approval_id="approval_1",
        refund_request={
            "refund_request_id": "refund_req_1",
            "refund_status": RefundStatus.WAITING_APPROVAL,
            "order_id": "ORD-20260623-0917",
            "amount": Decimal("1269"),
            "currency": "CNY",
            "expires_at": datetime(2026, 6, 29, 12, 0, tzinfo=UTC),
            "confirmation_hash": "sha256:must-not-persist",
            "policy_basis": ["refund_policy_v2026_06@2026.06#refund-auto-limit"],
        },
        tool_status="blocked",
        audit_event={"action": "approval.created", "actor": "agent", "detail": "approval created"},
        audit_events=[],
        trace_steps=[],
    )


def test_conversation_repository_appends_turn_and_sanitizes_last_response() -> None:
    repository, engine, database_path = make_repository()
    try:
        response = make_response()

        repository.append_turn(
            conversation_id="CASE-2406-002",
            case_id="CASE-2406-002",
            customer_message="real refund question",
            agent_response=response,
        )
        snapshot = repository.get_snapshot("CASE-2406-002")

        assert snapshot is not None
        assert [message.role for message in snapshot.messages] == ["customer", "agent", "system"]
        assert snapshot.messages[0].content == "real refund question"
        assert snapshot.messages[1].content == "Agent visible reply"
        assert snapshot.messages[0].approval_id == "approval_1"
        assert snapshot.messages[0].refund_request_id == "refund_req_1"
        assert snapshot.last_agent_response["approval_id"] == "approval_1"
        assert snapshot.last_agent_response["refund_request"]["refund_request_id"] == "refund_req_1"
        assert snapshot.last_agent_response["refund_request"]["confirmation_hash"] is None
        assert snapshot.last_agent_response["tool_results"] == {}
    finally:
        engine.dispose()
        database_path.unlink(missing_ok=True)


def test_conversation_repository_keeps_message_sequence_across_turns() -> None:
    repository, engine, database_path = make_repository()
    try:
        repository.append_turn("CASE-2406-002", "CASE-2406-002", "first", make_response())
        repository.append_turn("CASE-2406-002", "CASE-2406-002", "second", make_response())

        snapshot = repository.get_snapshot("CASE-2406-002")

        assert snapshot is not None
        assert [message.sequence_no for message in snapshot.messages] == [1, 2, 3, 4, 5, 6]
        assert [message.content for message in snapshot.messages if message.role == "customer"] == [
            "first",
            "second",
        ]
    finally:
        engine.dispose()
        database_path.unlink(missing_ok=True)
