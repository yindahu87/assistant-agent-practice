# Conversation Persistence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the in-process `_CASE_STATES` case conversation store with database-backed conversation persistence for real user messages and the last recoverable Agent response.

**Architecture:** Add `conversations` and `conversation_messages` SQLAlchemy models plus an Alembic migration, then introduce a `ConversationRepository` and a small conversation service boundary. `/api/agent/message` appends conversation turns; `GET /api/cases/{case_id}` restores messages and the last Agent response from the database, refreshing approval state from `approval_requests`.

**Tech Stack:** Python, FastAPI, Pydantic, SQLAlchemy ORM, Alembic, SQLite for default tests, PostgreSQL-compatible migrations, pytest, httpx ASGITransport.

---

## File Structure

- Modify: `backend/src/customer_agent/persistence/models.py`  
  Add `ConversationRecord` and `ConversationMessageRecord`.
- Modify: `backend/src/customer_agent/persistence/repositories.py`  
  Add sanitizer helpers and `ConversationRepository`.
- Create: `backend/migrations/versions/20260629_0004_conversations.py`  
  Create `conversations` and `conversation_messages`.
- Modify: `backend/tests/test_persistence_database.py`  
  Assert local bootstrap creates conversation tables.
- Create: `backend/tests/test_conversation_persistence.py`  
  Repository tests for append/read/order/sanitization.
- Modify: `backend/src/customer_agent/cases/service.py`  
  Replace `_CASE_STATES` reads/writes with `ConversationRepository`.
- Modify: `backend/src/customer_agent/api/agent.py`  
  Keep append call through case/conversation service; no business state duplication.
- Modify: `backend/tests/test_cases_api.py`  
  Add persistence-across-service-instance regression tests and update snapshot expectations if empty case behavior is already active.
- Modify: `docs/project-status.md`  
  Record milestone result, verification, limitations, and next step.

---

## Task 1: Add Database Schema Models

**Files:**
- Modify: `backend/src/customer_agent/persistence/models.py`
- Test: `backend/tests/test_persistence_database.py`

- [ ] **Step 1: Write the failing bootstrap test**

Add assertions to `test_initialize_database_creates_runtime_tables`:

```python
        assert {
            "approval_requests",
            "controlled_execution_keys",
            "refund_requests",
            "refund_records",
            "audit_events",
            "metric_events",
            "conversations",
            "conversation_messages",
        }.issubset(tables)
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_persistence_database.py::test_initialize_database_creates_runtime_tables -q
Pop-Location
```

Expected: FAIL because `conversations` and `conversation_messages` do not exist.

- [ ] **Step 3: Add SQLAlchemy models**

Add imports:

```python
from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
```

Add models:

```python
class ConversationRecord(Base):
    __tablename__ = "conversations"

    conversation_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(80), index=True)
    last_trace_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    last_agent_response_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConversationMessageRecord(Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (UniqueConstraint("conversation_id", "sequence_no"),)

    message_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        String(80),
        ForeignKey("conversations.conversation_id"),
        index=True,
    )
    sequence_no: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(40))
    content: Mapped[str] = mapped_column(Text)
    trace_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    approval_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    refund_request_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_persistence_database.py::test_initialize_database_creates_runtime_tables -q
Pop-Location
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/customer_agent/persistence/models.py backend/tests/test_persistence_database.py
git commit -m "feat: add conversation persistence models"
```

---

## Task 2: Add Alembic Migration

**Files:**
- Create: `backend/migrations/versions/20260629_0004_conversations.py`
- Test: `backend/tests/test_migrations.py`

- [ ] **Step 1: Write or update migration test**

If `tests/test_migrations.py` already asserts Alembic head exists, add a table check for the new migration path if the file has a helper for migration upgrade. Otherwise, rely on existing migration-state tests and the full backend pytest run in Step 4.

Concrete assertion to use when an upgraded engine is available:

```python
tables = set(inspect(engine).get_table_names())
assert "conversations" in tables
assert "conversation_messages" in tables
```

- [ ] **Step 2: Add migration file**

Create `backend/migrations/versions/20260629_0004_conversations.py`:

```python
from alembic import op
import sqlalchemy as sa


revision = "20260629_0004"
down_revision = "20260627_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("conversation_id", sa.String(length=80), primary_key=True),
        sa.Column("case_id", sa.String(length=80), nullable=False),
        sa.Column("last_trace_id", sa.String(length=80), nullable=True),
        sa.Column("last_agent_response_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_conversations_case_id", "conversations", ["case_id"])
    op.create_index("ix_conversations_last_trace_id", "conversations", ["last_trace_id"])

    op.create_table(
        "conversation_messages",
        sa.Column("message_id", sa.String(length=80), primary_key=True),
        sa.Column("conversation_id", sa.String(length=80), sa.ForeignKey("conversations.conversation_id"), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("trace_id", sa.String(length=80), nullable=True),
        sa.Column("approval_id", sa.String(length=80), nullable=True),
        sa.Column("refund_request_id", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("conversation_id", "sequence_no", name="uq_conversation_messages_conversation_sequence"),
    )
    op.create_index("ix_conversation_messages_conversation_id", "conversation_messages", ["conversation_id"])
    op.create_index("ix_conversation_messages_trace_id", "conversation_messages", ["trace_id"])
    op.create_index("ix_conversation_messages_approval_id", "conversation_messages", ["approval_id"])
    op.create_index("ix_conversation_messages_refund_request_id", "conversation_messages", ["refund_request_id"])


def downgrade() -> None:
    op.drop_index("ix_conversation_messages_refund_request_id", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_approval_id", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_trace_id", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_conversation_id", table_name="conversation_messages")
    op.drop_table("conversation_messages")
    op.drop_index("ix_conversations_last_trace_id", table_name="conversations")
    op.drop_index("ix_conversations_case_id", table_name="conversations")
    op.drop_table("conversations")
```

- [ ] **Step 3: Run migration tests**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_migrations.py tests/test_database_migration_state.py -q
Pop-Location
```

Expected: PASS.

- [ ] **Step 4: Commit**

```powershell
git add backend/migrations/versions/20260629_0004_conversations.py backend/tests/test_migrations.py
git commit -m "feat: add conversation persistence migration"
```

---

## Task 3: Add Conversation Repository and Sanitizer

**Files:**
- Modify: `backend/src/customer_agent/persistence/repositories.py`
- Create: `backend/tests/test_conversation_persistence.py`

- [ ] **Step 1: Write failing repository tests**

Create `backend/tests/test_conversation_persistence.py`:

```python
from pathlib import Path
from uuid import uuid4

from customer_agent.core.database import create_engine_for_url, create_session_factory, initialize_database
from customer_agent.orchestrator.schemas import AgentMessageResponse
from customer_agent.persistence.repositories import ConversationRepository


def make_repository() -> tuple[ConversationRepository, Path]:
    database_path = Path(".pytest-conversations") / f"{uuid4().hex}.db"
    database_path.parent.mkdir(exist_ok=True)
    engine = create_engine_for_url(f"sqlite:///{database_path}")
    initialize_database(engine)
    return ConversationRepository(create_session_factory(engine)), database_path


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
            "refund_status": "waiting_approval",
            "order_id": "ORD-20260623-0917",
            "amount": 1269,
            "currency": "CNY",
            "expires_at": "2026-06-29T12:00:00Z",
            "confirmation_hash": "sha256:must-not-persist",
            "policy_basis": ["refund_policy_v2026_06@2026.06#refund-auto-limit"],
        },
        tool_status="blocked",
        audit_event={"action": "approval.created", "actor": "agent", "detail": "approval created"},
        audit_events=[],
        trace_steps=[],
    )


def test_conversation_repository_appends_turn_and_sanitizes_last_response() -> None:
    repository, database_path = make_repository()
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
        database_path.unlink(missing_ok=True)


def test_conversation_repository_keeps_message_sequence_across_turns() -> None:
    repository, database_path = make_repository()
    try:
        repository.append_turn("CASE-2406-002", "CASE-2406-002", "first", make_response())
        repository.append_turn("CASE-2406-002", "CASE-2406-002", "second", make_response())

        snapshot = repository.get_snapshot("CASE-2406-002")

        assert snapshot is not None
        assert [message.sequence_no for message in snapshot.messages] == [1, 2, 3, 4, 5, 6]
        assert [message.content for message in snapshot.messages if message.role == "customer"] == ["first", "second"]
    finally:
        database_path.unlink(missing_ok=True)
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_conversation_persistence.py -q
Pop-Location
```

Expected: FAIL because `ConversationRepository` does not exist.

- [ ] **Step 3: Add repository schemas and sanitizer**

In `backend/src/customer_agent/persistence/repositories.py`, import:

```python
from dataclasses import dataclass

from customer_agent.domain.ids import new_id
from customer_agent.orchestrator.schemas import AgentMessageResponse
from customer_agent.persistence.models import ConversationMessageRecord, ConversationRecord
```

Add dataclasses:

```python
@dataclass(frozen=True)
class PersistedConversationMessage:
    message_id: str
    conversation_id: str
    sequence_no: int
    role: str
    content: str
    trace_id: str | None
    approval_id: str | None
    refund_request_id: str | None


@dataclass(frozen=True)
class PersistedConversationSnapshot:
    conversation_id: str
    case_id: str
    last_trace_id: str | None
    last_agent_response: dict
    messages: list[PersistedConversationMessage]
```

Add sanitizer:

```python
def sanitize_agent_response_for_conversation(response: AgentMessageResponse) -> dict:
    data = response.model_dump(mode="json")
    data["tool_results"] = {}
    refund_request = data.get("refund_request")
    if refund_request is not None:
        refund_request["confirmation_hash"] = None
    return data
```

- [ ] **Step 4: Add `ConversationRepository`**

```python
class ConversationRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def append_turn(
        self,
        conversation_id: str,
        case_id: str,
        customer_message: str,
        agent_response: AgentMessageResponse,
    ) -> None:
        now = datetime.now(UTC)
        last_agent_response = sanitize_agent_response_for_conversation(agent_response)
        approval_id = agent_response.approval_id
        refund_request_id = (
            agent_response.refund_request.refund_request_id
            if agent_response.refund_request is not None
            else None
        )
        with self._session_factory() as session:
            conversation = session.get(ConversationRecord, conversation_id)
            if conversation is None:
                conversation = ConversationRecord(
                    conversation_id=conversation_id,
                    case_id=case_id,
                    last_trace_id=agent_response.trace_id,
                    last_agent_response_json=json.dumps(last_agent_response, ensure_ascii=False),
                    created_at=now,
                    updated_at=now,
                )
                session.add(conversation)
                next_sequence = 1
            else:
                next_sequence = (
                    session.scalar(
                        select(ConversationMessageRecord.sequence_no)
                        .where(ConversationMessageRecord.conversation_id == conversation_id)
                        .order_by(ConversationMessageRecord.sequence_no.desc())
                    )
                    or 0
                ) + 1
                conversation.case_id = case_id
                conversation.last_trace_id = agent_response.trace_id
                conversation.last_agent_response_json = json.dumps(last_agent_response, ensure_ascii=False)
                conversation.updated_at = now

            system_content = (
                f"intent={agent_response.intent} · risk={agent_response.risk} · "
                f"tool_status={agent_response.tool_status}"
            )
            rows = [
                ("customer", customer_message),
                ("agent", agent_response.reply),
                ("system", system_content),
            ]
            for offset, (role, content) in enumerate(rows):
                session.add(
                    ConversationMessageRecord(
                        message_id=new_id("msg"),
                        conversation_id=conversation_id,
                        sequence_no=next_sequence + offset,
                        role=role,
                        content=content,
                        trace_id=agent_response.trace_id,
                        approval_id=approval_id,
                        refund_request_id=refund_request_id,
                        created_at=now,
                    )
                )
            session.commit()

    def get_snapshot(self, conversation_id: str) -> PersistedConversationSnapshot | None:
        with self._session_factory() as session:
            conversation = session.get(ConversationRecord, conversation_id)
            if conversation is None:
                return None
            records = session.scalars(
                select(ConversationMessageRecord)
                .where(ConversationMessageRecord.conversation_id == conversation_id)
                .order_by(ConversationMessageRecord.sequence_no.asc())
            ).all()
            return PersistedConversationSnapshot(
                conversation_id=conversation.conversation_id,
                case_id=conversation.case_id,
                last_trace_id=conversation.last_trace_id,
                last_agent_response=json.loads(conversation.last_agent_response_json or "{}"),
                messages=[
                    PersistedConversationMessage(
                        message_id=record.message_id,
                        conversation_id=record.conversation_id,
                        sequence_no=record.sequence_no,
                        role=record.role,
                        content=record.content,
                        trace_id=record.trace_id,
                        approval_id=record.approval_id,
                        refund_request_id=record.refund_request_id,
                    )
                    for record in records
                ],
            )

    def clear(self) -> None:
        with self._session_factory() as session:
            session.query(ConversationMessageRecord).delete()
            session.query(ConversationRecord).delete()
            session.commit()
```

- [ ] **Step 5: Run repository tests**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_conversation_persistence.py -q
Pop-Location
```

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add backend/src/customer_agent/persistence/repositories.py backend/tests/test_conversation_persistence.py
git commit -m "feat: persist conversation turns"
```

---

## Task 4: Replace `_CASE_STATES` in Case Service

**Files:**
- Modify: `backend/src/customer_agent/cases/service.py`
- Test: `backend/tests/test_cases_api.py`

- [ ] **Step 1: Write failing persistence-across-repository test**

Add this test to `backend/tests/test_cases_api.py`:

```python
@pytest.mark.anyio
async def test_case_snapshot_recovers_real_message_from_database_after_service_reload() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/agent/message",
            json={
                "conversation_id": "CASE-2406-002",
                "message": "persist this real customer question for ORD-20260623-0917",
            },
        )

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
```

This test is valuable only if the test database persists across both app instances. If the current test settings isolate each app with a fresh in-memory database, refactor the test to configure a file-backed SQLite URL with the existing settings override pattern used in persistence tests.

- [ ] **Step 2: Run test to verify it fails**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_cases_api.py::test_case_snapshot_recovers_real_message_from_database_after_service_reload -q
Pop-Location
```

Expected: FAIL because `cases/service.py` still uses `_CASE_STATES`.

- [ ] **Step 3: Modify case service imports**

In `backend/src/customer_agent/cases/service.py`, add:

```python
from customer_agent.core.database import SessionLocal
from customer_agent.persistence.repositories import ConversationRepository
```

Create repository:

```python
conversation_repository = ConversationRepository(SessionLocal)
```

- [ ] **Step 4: Replace state write**

Change `record_case_agent_turn` to:

```python
def record_case_agent_turn(conversation_id: str, user_message: str, response: AgentMessageResponse) -> None:
    item = get_case(conversation_id)
    if item is None:
        return
    conversation_repository.append_turn(
        conversation_id=conversation_id,
        case_id=item.case_id,
        customer_message=user_message,
        agent_response=response,
    )
```

- [ ] **Step 5: Replace snapshot read**

Add mapper:

```python
def _messages_from_persisted(snapshot) -> list[CaseMessage]:
    role_map = {"customer": "\u5ba2\u6237", "agent": "Agent", "system": "\u7cfb\u7edf"}
    return [
        CaseMessage(
            id=message.message_id,
            role=role_map[message.role],
            text=message.content,
        )
        for message in snapshot.messages
    ]
```

Change the top of `build_case_snapshot`:

```python
def build_case_snapshot(item: CaseSummary) -> CaseSnapshotResponse:
    persisted = conversation_repository.get_snapshot(item.case_id)
    if persisted is not None:
        last_turn = AgentMessageResponse(**persisted.last_agent_response)
        refreshed_turn = _refresh_approval_status(last_turn)
        return CaseSnapshotResponse(
            case=item,
            messages=_messages_from_persisted(persisted),
            last_turn=refreshed_turn,
            observability=observability_store.snapshot(item.case_id),
        )

    customer_text = build_customer_message(item)
    ...
```

Keep the legacy default mock snapshot path only for case selection compatibility. Do not call `conversation_repository.append_turn` from the default mock snapshot path, because selecting a mock case should not create a real conversation.

- [ ] **Step 6: Remove `_CASE_STATES` usage**

Delete:

```python
_CASE_STATES: dict[str, tuple[list[CaseMessage], AgentMessageResponse]] = {}
```

Delete `_snapshot_from_state` or leave only helper functions that no longer depend on `_CASE_STATES`.

- [ ] **Step 7: Run case API tests**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_cases_api.py -q
Pop-Location
```

Expected: PASS.

- [ ] **Step 8: Commit**

```powershell
git add backend/src/customer_agent/cases/service.py backend/tests/test_cases_api.py
git commit -m "feat: restore case conversations from database"
```

---

## Task 5: Verify Dynamic Approval Refresh Still Uses Approval Facts

**Files:**
- Modify: `backend/tests/test_cases_api.py`
- Modify: `backend/src/customer_agent/cases/service.py` if needed

- [ ] **Step 1: Strengthen existing approval refresh test**

Update `test_case_snapshot_refreshes_approval_status_after_decision` so it creates the high-value turn through `/api/agent/message` first:

```python
await client.post(
    "/api/agent/message",
    json={
        "conversation_id": "CASE-2406-002",
        "message": "I want refund for ORD-20260623-0917",
    },
)
first_response = await client.get("/api/cases/CASE-2406-002")
approval_id = first_response.json()["last_turn"]["approval_id"]
```

Keep assertions:

```python
assert snapshot_response.json()["last_turn"]["approval_id"] == approval_id
assert snapshot_response.json()["last_turn"]["approval_status"] == "approval_approved"
assert snapshot_response.json()["last_turn"]["tool_status"] == "ready_to_execute"
```

- [ ] **Step 2: Run test**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_cases_api.py::test_case_snapshot_refreshes_approval_status_after_decision -q
Pop-Location
```

Expected: PASS. If it fails, fix `_refresh_approval_status` to operate on the restored `AgentMessageResponse`.

- [ ] **Step 3: Commit**

```powershell
git add backend/tests/test_cases_api.py backend/src/customer_agent/cases/service.py
git commit -m "test: verify conversation approval refresh"
```

---

## Task 6: Run Full Verification and Update Project Status

**Files:**
- Modify: `docs/project-status.md`
- Optionally modify: `docs/decisions.md` if a durable design decision needs recording

- [ ] **Step 1: Run focused backend tests**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_conversation_persistence.py tests/test_cases_api.py tests/test_persistence_database.py tests/test_migrations.py -q
Pop-Location
```

Expected: PASS.

- [ ] **Step 2: Run full backend tests**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest
Pop-Location
```

Expected: PASS or existing unrelated skipped tests only. Existing pytest cache permission warnings may appear; they are not business failures.

- [ ] **Step 3: Run frontend smoke tests**

```powershell
Push-Location frontend
$env:CI='true'
pnpm test -- src/App.test.tsx
pnpm build
Pop-Location
```

Expected: PASS. If Vite/Rolldown reports Windows `spawn EPERM`, rerun with elevated sandbox permissions.

- [ ] **Step 4: Update project status**

Append to `docs/project-status.md`:

```markdown
## Conversation Persistence（2026-06-29）

本阶段完成会话事实持久化，替换 `_CASE_STATES` 的核心职责。真实用户输入、Agent 面向用户回复、必要系统事件和 `trace_id` / `approval_id` / `refund_request_id` 引用现在保存到 `conversations` 与 `conversation_messages`。

作用：
- 后端进程重启后可以从数据库恢复真实会话。
- 审批、退款、执行、幂等仍以各自事实表为准，会话表只保存引用。
- `confirmation_hash`、模型内部推理和原始敏感工具结果不会写入会话表。

验证：
- `tests/test_conversation_persistence.py`
- `tests/test_cases_api.py`
- `tests/test_persistence_database.py`
- `tests/test_migrations.py`
- 后端完整 pytest
- 前端 App 测试和 build

遗留：
- 左侧 mock case 队列仍未入库。
- 前端 selected case 与 UI 面板状态仍只存在浏览器本地。
- 下一步可做 message-level idempotency，避免重复提交同一用户消息产生重复会话轮次。
```

- [ ] **Step 5: Commit docs**

```powershell
git add docs/project-status.md docs/decisions.md
git commit -m "docs: update conversation persistence status"
```

---

## Plan Self-Review

- Spec coverage: covered schema, repository, sanitizer, case snapshot restore, `/api/agent/message` write path, migration, tests, and documentation.
- Placeholder scan: no TBD/TODO placeholders. The only conditional instruction is tied to existing test infrastructure differences and includes a concrete fallback.
- Type consistency: model names, repository names, and fields are consistent across tasks.
- Boundary check: plan does not persist mock case queue, frontend selected case, UI panel state, model internal reasoning, raw sensitive tool results, or `confirmation_hash`.
- Risk: the dirty worktree already contains many unrelated changes. Implementers must stage only files touched by each task and must not revert unrelated user changes.
