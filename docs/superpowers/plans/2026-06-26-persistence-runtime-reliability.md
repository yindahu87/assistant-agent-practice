# 持久化与运行时可靠性实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把当前进程内状态逐步迁移到可替换的持久化边界，为后续 PostgreSQL 生产接入打基础，同时保留现有 Agent、审批、审计和 Eval 行为。

**Architecture:** 第一轮不直接引入真实外部 PostgreSQL 服务，而是在后端新增 SQLAlchemy session 与 repository 端口，先用本地 SQLite-backed 实现替换最危险的进程内状态。业务层只依赖 repository/service 接口，后续把 `CUSTOMER_AGENT_DATABASE_URL` 切到 PostgreSQL 时不重写 Agent 编排逻辑。

**Tech Stack:** Python 3.12、FastAPI、Pydantic v2、SQLAlchemy 2.x、SQLite local file、pytest；后续生产增强使用 PostgreSQL、Alembic、连接池、Redis/Celery 和 OpenTelemetry。

---

## Scope Check

本计划只覆盖生产化阶段的第一块：持久化与运行时可靠性。它不接入真实支付、真实物流、真实 LLM、真实 Redis、Celery、pgvector 或文档解析流水线。

优先级按风险排序：

- 审批单不能只存在进程内，否则服务重启后高金额退款审批丢失。
- 受控执行幂等键不能只存在进程内，否则重启后可能重复执行受控工具。
- 审计事件必须 append-only 持久化，否则无法形成可靠证据链。
- 健康检查要能区分 API 存活和持久化层不可用。

## Target File Structure

```text
backend/src/customer_agent/
  core/
    config.py
    database.py
  persistence/
    __init__.py
    models.py
    repositories.py
  approval/
    service.py
    execution.py
  observability/
    store.py
  api/
    health.py
backend/tests/
  test_persistence_database.py
  test_approval_persistence.py
  test_execution_idempotency_persistence.py
  test_observability_persistence.py
  test_health.py
docs/
  plan.md
  project-status.md
  decisions.md
```

## Module Boundaries

- `core.database`: owns SQLAlchemy engine/session creation and schema bootstrap for local MVP.
- `persistence.models`: owns SQLAlchemy table mappings only; no business decisions.
- `persistence.repositories`: owns read/write persistence methods and JSON serialization boundaries.
- `approval.service`: keeps HITL business API, delegates storage to `ApprovalRepository`.
- `approval.execution`: keeps Tool Runtime execution decision, delegates idempotency key storage to `ExecutionRepository`.
- `observability.store`: keeps snapshot API, delegates audit/metrics storage to repository where needed.
- `api.health`: reports app status plus database connectivity status.

---

### Task 1: Database Session and Schema Bootstrap

**Files:**
- Modify: `backend/src/customer_agent/core/config.py`
- Create: `backend/src/customer_agent/core/database.py`
- Create: `backend/src/customer_agent/persistence/__init__.py`
- Create: `backend/src/customer_agent/persistence/models.py`
- Test: `backend/tests/test_persistence_database.py`

- [x] **Step 1: Write the failing database bootstrap test**

Create `backend/tests/test_persistence_database.py`:

```python
from sqlalchemy import inspect

from customer_agent.core.database import create_engine_for_url, create_session_factory, initialize_database


def test_initialize_database_creates_runtime_tables(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'agent.db'}"
    engine = create_engine_for_url(database_url)

    initialize_database(engine)

    tables = set(inspect(engine).get_table_names())
    assert {
        "approval_requests",
        "controlled_execution_keys",
        "audit_events",
        "metric_events",
    }.issubset(tables)


def test_session_factory_can_round_trip_connection(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'agent.db'}"
    engine = create_engine_for_url(database_url)
    initialize_database(engine)
    session_factory = create_session_factory(engine)

    with session_factory() as session:
        assert session.execute("SELECT 1").scalar_one() == 1
```

- [x] **Step 2: Run test to verify it fails**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_persistence_database.py
Pop-Location
```

Expected: FAIL with missing `customer_agent.core.database`.

- [x] **Step 3: Implement SQLAlchemy models and database helpers**

Create `backend/src/customer_agent/persistence/__init__.py`:

```python
"""Persistence adapters for production-readiness work."""
```

Create `backend/src/customer_agent/persistence/models.py`:

```python
from datetime import UTC, datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ApprovalRequestRecord(Base):
    __tablename__ = "approval_requests"

    approval_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    trace_id: Mapped[str] = mapped_column(String(80), index=True)
    conversation_id: Mapped[str] = mapped_column(String(80), index=True)
    action: Mapped[str] = mapped_column(String(80))
    resource_type: Mapped[str] = mapped_column(String(80))
    resource_id: Mapped[str] = mapped_column(String(120))
    tool_name: Mapped[str] = mapped_column(String(120))
    args_masked_json: Mapped[str] = mapped_column(Text)
    policy_basis_json: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)
    approval_status: Mapped[str] = mapped_column(String(80), index=True)
    approver_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decision_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ControlledExecutionKeyRecord(Base):
    __tablename__ = "controlled_execution_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    approval_id: Mapped[str] = mapped_column(String(80), index=True)
    tool_name: Mapped[str] = mapped_column(String(120))
    trace_id: Mapped[str] = mapped_column(String(80), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class AuditEventRecord(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(String(80), index=True)
    trace_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(120), index=True)
    actor: Mapped[str] = mapped_column(String(80))
    detail: Mapped[str] = mapped_column(Text)
    resource_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class MetricEventRecord(Base):
    __tablename__ = "metric_events"
    __table_args__ = (UniqueConstraint("conversation_id", "metric_name", "source_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(String(80), index=True)
    metric_name: Mapped[str] = mapped_column(String(120), index=True)
    metric_value: Mapped[int] = mapped_column(Integer, default=0)
    source_key: Mapped[str] = mapped_column(String(180), default="default")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
```

Create `backend/src/customer_agent/core/database.py`:

```python
from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from customer_agent.core.config import get_settings
from customer_agent.persistence.models import Base


def create_engine_for_url(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, future=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


engine = create_engine_for_url(get_settings().database_url)
SessionLocal = create_session_factory(engine)


def initialize_database(target_engine: Engine = engine) -> None:
    Base.metadata.create_all(bind=target_engine)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def check_database() -> bool:
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1")).scalar_one()
        return True
    except Exception:
        return False
```

Verify `backend/src/customer_agent/core/config.py` contains this field on `Settings`; add it if the field is missing:

```python
database_url: str = "sqlite:///./customer_agent.db"
```

- [x] **Step 4: Run test to verify it passes**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_persistence_database.py
Pop-Location
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/customer_agent/core backend/src/customer_agent/persistence backend/tests/test_persistence_database.py
git commit -m "feat: add database persistence foundation"
```

---

### Task 2: Persistent Approval Repository

**Files:**
- Modify: `backend/src/customer_agent/persistence/repositories.py`
- Modify: `backend/src/customer_agent/approval/service.py`
- Test: `backend/tests/test_approval_persistence.py`

- [x] **Step 1: Write failing approval persistence test**

Create `backend/tests/test_approval_persistence.py`:

```python
from customer_agent.approval.schemas import ApprovalDecisionCreate, ApprovalRequestCreate
from customer_agent.approval.service import ApprovalService
from customer_agent.core.database import create_engine_for_url, create_session_factory, initialize_database
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.persistence.repositories import ApprovalRepository


def make_service(tmp_path) -> ApprovalService:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'agent.db'}")
    initialize_database(engine)
    return ApprovalService(ApprovalRepository(create_session_factory(engine)))


def test_approval_survives_service_recreation(tmp_path) -> None:
    service = make_service(tmp_path)
    created = service.create(
        ApprovalRequestCreate(
            trace_id="trace_1",
            conversation_id="conv_1",
            action="refund_review",
            resource_type="order",
            resource_id="ORD-1",
            tool_name="execute_refund",
            args_masked={"order_id": "ORD-1", "amount": 1269},
            policy_basis=["refund_policy_v2026_06@2026.06#refund-auto-limit"],
            recommendation="manual review",
        )
    )

    recreated = make_service(tmp_path)
    loaded = recreated.get(created.approval_id)

    assert loaded is not None
    assert loaded.approval_id == created.approval_id
    assert loaded.args_masked["amount"] == 1269
    assert loaded.policy_basis == ["refund_policy_v2026_06@2026.06#refund-auto-limit"]


def test_approval_decision_is_persisted(tmp_path) -> None:
    service = make_service(tmp_path)
    created = service.create(
        ApprovalRequestCreate(
            trace_id="trace_1",
            conversation_id="conv_1",
            action="refund_review",
            resource_type="order",
            resource_id="ORD-1",
            tool_name="execute_refund",
            args_masked={"order_id": "ORD-1", "amount": 1269},
            policy_basis=["citation"],
            recommendation="manual review",
        )
    )

    service.approve(created.approval_id, ApprovalDecisionCreate(approver_id="lead_1", comment="ok"))
    loaded = make_service(tmp_path).get(created.approval_id)

    assert loaded is not None
    assert loaded.approval_status == ApprovalStatus.APPROVAL_APPROVED
    assert loaded.approver_id == "lead_1"
    assert loaded.decision_comment == "ok"
```

- [x] **Step 2: Run test to verify it fails**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_approval_persistence.py
Pop-Location
```

Expected: FAIL with missing `ApprovalRepository`.

- [x] **Step 3: Implement repository and inject it into service**

Create or modify `backend/src/customer_agent/persistence/repositories.py`:

```python
import json
from collections.abc import Callable

from sqlalchemy.orm import Session, sessionmaker

from customer_agent.approval.schemas import ApprovalRequest
from customer_agent.persistence.models import ApprovalRequestRecord


SessionFactory = sessionmaker[Session] | Callable[[], Session]


class ApprovalRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def save(self, approval: ApprovalRequest) -> ApprovalRequest:
        with self._session_factory() as session:
            record = ApprovalRequestRecord(
                approval_id=approval.approval_id,
                trace_id=approval.trace_id,
                conversation_id=approval.conversation_id,
                action=approval.action,
                resource_type=approval.resource_type,
                resource_id=approval.resource_id,
                tool_name=approval.tool_name,
                args_masked_json=json.dumps(approval.args_masked, ensure_ascii=False),
                policy_basis_json=json.dumps(approval.policy_basis, ensure_ascii=False),
                recommendation=approval.recommendation,
                approval_status=approval.approval_status.value,
                approver_id=approval.approver_id,
                decision_comment=approval.decision_comment,
                decided_at=approval.decided_at,
                created_at=approval.created_at,
                expires_at=approval.expires_at,
            )
            session.merge(record)
            session.commit()
        return approval

    def get(self, approval_id: str) -> ApprovalRequest | None:
        with self._session_factory() as session:
            record = session.get(ApprovalRequestRecord, approval_id)
            if record is None:
                return None
            return ApprovalRequest(
                approval_id=record.approval_id,
                trace_id=record.trace_id,
                conversation_id=record.conversation_id,
                action=record.action,
                resource_type=record.resource_type,
                resource_id=record.resource_id,
                tool_name=record.tool_name,
                args_masked=json.loads(record.args_masked_json),
                policy_basis=json.loads(record.policy_basis_json),
                recommendation=record.recommendation,
                approval_status=record.approval_status,
                approver_id=record.approver_id,
                decision_comment=record.decision_comment,
                decided_at=record.decided_at,
                created_at=record.created_at,
                expires_at=record.expires_at,
            )
```

Modify `backend/src/customer_agent/approval/service.py`:

```python
from datetime import UTC, datetime

from customer_agent.approval.schemas import ApprovalDecisionCreate, ApprovalRequest, ApprovalRequestCreate
from customer_agent.core.database import SessionLocal, initialize_database
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.persistence.repositories import ApprovalRepository


class ApprovalService:
    def __init__(self, repository: ApprovalRepository | None = None) -> None:
        self._repository = repository or ApprovalRepository(SessionLocal)

    def create(self, payload: ApprovalRequestCreate) -> ApprovalRequest:
        request = ApprovalRequest(**payload.model_dump())
        return self._repository.save(request)

    def get(self, approval_id: str) -> ApprovalRequest | None:
        return self._repository.get(approval_id)

    def approve(self, approval_id: str, decision: ApprovalDecisionCreate) -> ApprovalRequest | None:
        return self._decide(approval_id, decision, ApprovalStatus.APPROVAL_APPROVED)

    def reject(self, approval_id: str, decision: ApprovalDecisionCreate) -> ApprovalRequest | None:
        return self._decide(approval_id, decision, ApprovalStatus.APPROVAL_REJECTED)

    def _decide(
        self,
        approval_id: str,
        decision: ApprovalDecisionCreate,
        status: ApprovalStatus,
    ) -> ApprovalRequest | None:
        current = self._repository.get(approval_id)
        if current is None:
            return None
        updated = current.model_copy(
            update={
                "approval_status": status,
                "approver_id": decision.approver_id,
                "decision_comment": decision.comment,
                "decided_at": datetime.now(UTC),
            }
        )
        return self._repository.save(updated)


initialize_database()
approval_service = ApprovalService()
```

- [x] **Step 4: Run approval tests and full backend tests**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_approval_persistence.py tests/test_approval_memory_contracts.py tests/test_agent_message_api.py
Pop-Location
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/customer_agent/persistence backend/src/customer_agent/approval backend/tests/test_approval_persistence.py
git commit -m "feat: persist approval requests"
```

---

### Task 3: Persistent Controlled Execution Idempotency

**Files:**
- Modify: `backend/src/customer_agent/persistence/repositories.py`
- Modify: `backend/src/customer_agent/approval/execution.py`
- Test: `backend/tests/test_execution_idempotency_persistence.py`

- [x] **Step 1: Write failing idempotency test**

Create `backend/tests/test_execution_idempotency_persistence.py`:

```python
from customer_agent.approval.schemas import ApprovalRequest
from customer_agent.approval.execution import ApprovalExecutionService
from customer_agent.core.database import create_engine_for_url, create_session_factory, initialize_database
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.persistence.repositories import ExecutionRepository


def make_execution_service(tmp_path) -> ApprovalExecutionService:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'agent.db'}")
    initialize_database(engine)
    return ApprovalExecutionService(ExecutionRepository(create_session_factory(engine)))


def approved_request() -> ApprovalRequest:
    return ApprovalRequest(
        approval_id="approval_1",
        trace_id="trace_1",
        conversation_id="conv_1",
        action="refund_review",
        resource_type="order",
        resource_id="ORD-1",
        tool_name="execute_refund",
        args_masked={"order_id": "ORD-1", "amount": 1269},
        policy_basis=["citation"],
        recommendation="manual review",
        approval_status=ApprovalStatus.APPROVAL_APPROVED,
    )


def test_idempotency_key_survives_service_recreation(tmp_path) -> None:
    first = make_execution_service(tmp_path).execute(approved_request())
    second = make_execution_service(tmp_path).execute(approved_request())

    assert first.status == "success"
    assert second.status == "blocked"
    assert second.block_reason == "idempotency_key_reused"
```

- [x] **Step 2: Run test to verify it fails**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_execution_idempotency_persistence.py
Pop-Location
```

Expected: FAIL because idempotency is still process-local.

- [x] **Step 3: Add execution repository**

Append to `backend/src/customer_agent/persistence/repositories.py`:

```python
from sqlalchemy.exc import IntegrityError

from customer_agent.persistence.models import ControlledExecutionKeyRecord


class ExecutionRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def reserve_idempotency_key(
        self,
        *,
        idempotency_key: str,
        approval_id: str,
        tool_name: str,
        trace_id: str,
    ) -> bool:
        with self._session_factory() as session:
            session.add(
                ControlledExecutionKeyRecord(
                    idempotency_key=idempotency_key,
                    approval_id=approval_id,
                    tool_name=tool_name,
                    trace_id=trace_id,
                )
            )
            try:
                session.commit()
                return True
            except IntegrityError:
                session.rollback()
                return False
```

Modify `backend/src/customer_agent/approval/execution.py`:

```python
from customer_agent.approval.schemas import (
    ApprovalRequest,
    ControlledToolAuditEvent,
    ControlledToolExecutionResponse,
)
from customer_agent.core.database import SessionLocal
from customer_agent.domain.enums import Intent
from customer_agent.persistence.repositories import ExecutionRepository
from customer_agent.tool_runtime.runtime import ToolRuntime
from customer_agent.tool_runtime.schemas import ToolCallRequest
from customer_agent.tools.write_tools import build_write_tool_registry


class ApprovalExecutionService:
    def __init__(self, repository: ExecutionRepository | None = None) -> None:
        self._repository = repository or ExecutionRepository(SessionLocal)

    def execute(self, approval: ApprovalRequest) -> ControlledToolExecutionResponse:
        idempotency_key = f"{approval.tool_name}:{approval.approval_id}"
        reserved = self._repository.reserve_idempotency_key(
            idempotency_key=idempotency_key,
            approval_id=approval.approval_id,
            tool_name=approval.tool_name,
            trace_id=approval.trace_id,
        )
        if not reserved:
            return self._blocked(approval, idempotency_key, "idempotency_key_reused")

        runtime = ToolRuntime(build_write_tool_registry())
        result = runtime.run(
            ToolCallRequest(
                trace_id=approval.trace_id,
                intent=Intent.REFUND_REQUEST,
                tool_name=approval.tool_name,
                args=approval.args_masked,
                allowed_tools={approval.tool_name},
                approval_status=approval.approval_status,
                idempotency_key=idempotency_key,
            )
        )
        if result.status == "success":
            return ControlledToolExecutionResponse(
                approval_id=approval.approval_id,
                trace_id=approval.trace_id,
                tool_name=approval.tool_name,
                status="success",
                result=result.result,
                idempotency_key=idempotency_key,
                audit_event=ControlledToolAuditEvent(
                    action="refund.executed",
                    actor="tool",
                    detail="approved execution completed",
                    resource_type=approval.resource_type,
                    resource_id=approval.resource_id,
                ),
            )
        return self._blocked(approval, idempotency_key, result.block_reason or "tool_blocked")

    def _blocked(
        self,
        approval: ApprovalRequest,
        idempotency_key: str,
        reason: str,
    ) -> ControlledToolExecutionResponse:
        return ControlledToolExecutionResponse(
            approval_id=approval.approval_id,
            trace_id=approval.trace_id,
            tool_name=approval.tool_name,
            status="blocked",
            block_reason=reason,
            idempotency_key=idempotency_key,
            audit_event=ControlledToolAuditEvent(
                action="refund.blocked",
                actor="tool",
                detail=reason,
                resource_type=approval.resource_type,
                resource_id=approval.resource_id,
            ),
        )


approval_execution_service = ApprovalExecutionService()
```

- [x] **Step 4: Run idempotency and approval execution tests**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_execution_idempotency_persistence.py tests/test_tool_runtime_execution.py
Pop-Location
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/customer_agent/persistence backend/src/customer_agent/approval/execution.py backend/tests/test_execution_idempotency_persistence.py
git commit -m "feat: persist controlled execution idempotency"
```

---

### Task 4: Persistent Audit and Metrics Events

**Files:**
- Modify: `backend/src/customer_agent/persistence/repositories.py`
- Modify: `backend/src/customer_agent/observability/store.py`
- Test: `backend/tests/test_observability_persistence.py`

- [x] **Step 1: Write failing observability persistence test**

Create `backend/tests/test_observability_persistence.py`:

```python
from customer_agent.core.database import create_engine_for_url, create_session_factory, initialize_database
from customer_agent.observability.schemas import ObservabilityAuditEvent
from customer_agent.observability.store import ObservabilityStore
from customer_agent.persistence.repositories import ObservabilityRepository


def make_store(tmp_path) -> ObservabilityStore:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'agent.db'}")
    initialize_database(engine)
    return ObservabilityStore(ObservabilityRepository(create_session_factory(engine)))


def test_audit_event_survives_store_recreation(tmp_path) -> None:
    store = make_store(tmp_path)
    store.record_audit_event(
        "conv_1",
        ObservabilityAuditEvent(
            action="approval.created",
            actor="agent",
            detail="risk=high",
            trace_id="trace_1",
            resource_type="order",
            resource_id="ORD-1",
        ),
    )

    snapshot = make_store(tmp_path).snapshot("conv_1")

    assert [event.action for event in snapshot.audit_events] == ["approval.created"]
    assert snapshot.audit_events[0].trace_id == "trace_1"


def test_metric_increment_survives_store_recreation(tmp_path) -> None:
    store = make_store(tmp_path)
    store.increment_metric("conv_1", "request_count")
    store.increment_metric("conv_1", "request_count")

    snapshot = make_store(tmp_path).snapshot("conv_1")

    assert snapshot.metrics["request_count"] == 2
```

- [x] **Step 2: Run test to verify it fails**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_observability_persistence.py
Pop-Location
```

Expected: FAIL with missing repository/store methods.

- [x] **Step 3: Add observability repository**

Append to `backend/src/customer_agent/persistence/repositories.py`:

```python
from datetime import UTC, datetime
from sqlalchemy import select

from customer_agent.observability.schemas import ObservabilityAuditEvent
from customer_agent.persistence.models import AuditEventRecord, MetricEventRecord


class ObservabilityRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def append_audit_event(self, conversation_id: str, event: ObservabilityAuditEvent) -> None:
        with self._session_factory() as session:
            session.add(
                AuditEventRecord(
                    conversation_id=conversation_id,
                    trace_id=event.trace_id,
                    action=event.action,
                    actor=event.actor,
                    detail=event.detail,
                    resource_type=event.resource_type,
                    resource_id=event.resource_id,
                )
            )
            session.commit()

    def list_audit_events(self, conversation_id: str) -> list[ObservabilityAuditEvent]:
        with self._session_factory() as session:
            records = session.scalars(
                select(AuditEventRecord)
                .where(AuditEventRecord.conversation_id == conversation_id)
                .order_by(AuditEventRecord.id.asc())
            ).all()
            return [
                ObservabilityAuditEvent(
                    action=record.action,
                    actor=record.actor,
                    detail=record.detail,
                    trace_id=record.trace_id,
                    resource_type=record.resource_type,
                    resource_id=record.resource_id,
                )
                for record in records
            ]

    def increment_metric(self, conversation_id: str, metric_name: str, source_key: str = "default") -> None:
        with self._session_factory() as session:
            record = session.scalar(
                select(MetricEventRecord).where(
                    MetricEventRecord.conversation_id == conversation_id,
                    MetricEventRecord.metric_name == metric_name,
                    MetricEventRecord.source_key == source_key,
                )
            )
            if record is None:
                record = MetricEventRecord(
                    conversation_id=conversation_id,
                    metric_name=metric_name,
                    metric_value=0,
                    source_key=source_key,
                )
                session.add(record)
            record.metric_value += 1
            record.updated_at = datetime.now(UTC)
            session.commit()

    def get_metrics(self, conversation_id: str) -> dict[str, int]:
        with self._session_factory() as session:
            records = session.scalars(
                select(MetricEventRecord).where(MetricEventRecord.conversation_id == conversation_id)
            ).all()
            metrics: dict[str, int] = {}
            for record in records:
                metrics[record.metric_name] = metrics.get(record.metric_name, 0) + record.metric_value
            return metrics
```

- [x] **Step 4: Add store methods and wire repository without removing trace behavior**

Modify `backend/src/customer_agent/observability/store.py` so `ObservabilityStore.__init__` accepts an optional repository:

```python
from customer_agent.core.database import SessionLocal
from customer_agent.persistence.repositories import ObservabilityRepository


class ObservabilityStore:
    def __init__(self, repository: ObservabilityRepository | None = None) -> None:
        self._repository = repository or ObservabilityRepository(SessionLocal)
        self._trace_ids: dict[str, str] = {}
        self._trace_steps: dict[str, list[ObservabilityTraceStep]] = defaultdict(list)
        self._audit_events: dict[str, list[ObservabilityAuditEvent]] = defaultdict(list)
        self._metrics: dict[str, Counter[str]] = defaultdict(Counter)
```

Add explicit methods:

```python
    def record_audit_event(self, conversation_id: str, event: ObservabilityAuditEvent) -> None:
        self._audit_events[conversation_id].append(event)
        self._repository.append_audit_event(conversation_id, event)

    def increment_metric(self, conversation_id: str, metric_name: str) -> None:
        self._metrics[conversation_id][metric_name] += 1
        self._repository.increment_metric(conversation_id, metric_name)
```

In `snapshot`, merge repository data:

```python
    def snapshot(self, conversation_id: str) -> ConversationObservabilitySnapshot:
        metrics = dict(self._metrics.get(conversation_id, Counter()))
        persisted_metrics = self._repository.get_metrics(conversation_id)
        for key, value in persisted_metrics.items():
            metrics[key] = max(metrics.get(key, 0), value)
        audit_events = list(self._audit_events.get(conversation_id, []))
        persisted_events = self._repository.list_audit_events(conversation_id)
        if persisted_events and not audit_events:
            audit_events = persisted_events
        return ConversationObservabilitySnapshot(
            conversation_id=conversation_id,
            trace_id=self._trace_ids.get(conversation_id),
            trace_steps=list(self._trace_steps.get(conversation_id, [])),
            audit_events=audit_events,
            metrics=self._with_dashboard_metrics(metrics),
        )
```

Do not remove existing `record_agent_response`, `record_approval_decision`, or `record_execution`. Update these methods so every place that currently appends an `ObservabilityAuditEvent` also calls `self.record_audit_event(conversation_id, event)`, and every place that currently increments `_metrics[conversation_id][metric_name]` also calls `self.increment_metric(conversation_id, metric_name)`.

- [x] **Step 5: Run observability tests**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_observability_persistence.py tests/test_observability_api.py
Pop-Location
```

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add backend/src/customer_agent/persistence backend/src/customer_agent/observability backend/tests/test_observability_persistence.py
git commit -m "feat: persist observability events"
```

---

### Task 5: Database-Aware Health Check

**Files:**
- Modify: `backend/src/customer_agent/api/health.py`
- Test: `backend/tests/test_health.py`

- [x] **Step 1: Write failing health test**

Modify `backend/tests/test_health.py`:

```python
from fastapi.testclient import TestClient

from customer_agent.main import create_app


def test_health_endpoint_returns_database_status() -> None:
    client = TestClient(create_app())
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "ecommerce-customer-agent"
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert body["database"]["status"] == "ok"
```

- [x] **Step 2: Run test to verify it fails**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_health.py
Pop-Location
```

Expected: FAIL because response lacks `database`.

- [x] **Step 3: Update health API**

Modify `backend/src/customer_agent/api/health.py`:

```python
from fastapi import APIRouter

from customer_agent.core.config import get_settings
from customer_agent.core.database import check_database

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict[str, object]:
    settings = get_settings()
    database_ok = check_database()
    return {
        "service": settings.service_name,
        "status": "ok" if database_ok else "degraded",
        "environment": settings.environment,
        "database": {"status": "ok" if database_ok else "unavailable"},
    }
```

- [x] **Step 4: Run health and backend tests**

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_health.py
.venv\Scripts\python.exe -m pytest
Pop-Location
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/customer_agent/api/health.py backend/tests/test_health.py
git commit -m "feat: report database health"
```

---

### Task 6: Documentation and Stage Status

**Files:**
- Modify: `docs/plan.md`
- Modify: `docs/decisions.md`
- Modify: `docs/project-status.md`

- [x] **Step 1: Update plan docs**

Append to `docs/plan.md`:

```markdown
## 阶段 6：持久化与运行时可靠性

任务：

- 新增 SQLAlchemy 数据库边界，先用 SQLite-backed 实现，后续可切换 PostgreSQL。
- 将 HITL Approval 从进程内 dict 迁移到 repository-backed 持久化存储。
- 将受控工具执行幂等键从进程内 set 迁移到持久化唯一约束。
- 将关键 Audit Event 和 Metrics Event 持久化，保留可审计证据链。
- 健康检查区分 API 存活和数据库可用性。

验收条件：

- 服务重启或 service 重新实例化后仍能读取审批单和审批决策。
- 审批通过后的受控执行幂等键在 service 重新实例化后仍能阻断重复执行。
- Audit Trail 和 Dashboard 核心计数至少对审批、执行和关键 Agent 响应具备持久化来源。
- `/api/health` 返回数据库状态。
- 后端完整 `pytest` 通过。
```

- [x] **Step 2: Update decision docs**

Append to `docs/decisions.md`:

```markdown
## 10. 生产化先做持久化边界，再切真实 PostgreSQL

决策：生产化阶段第一步先把审批单、执行幂等键、审计事件和核心指标从进程内状态迁移到 repository/service 边界，并使用 SQLite-backed 实现验证行为；随后再把 `CUSTOMER_AGENT_DATABASE_URL` 切到 PostgreSQL。

原因：当前最大风险不是数据库品牌，而是高风险动作证据链和幂等状态会随进程重启丢失。先稳定持久化边界，可以在不引入外部依赖和凭证风险的前提下验证业务行为；后续切 PostgreSQL 时只替换配置和迁移层，不重写 Agent 编排、审批和 Tool Runtime。
```

- [x] **Step 3: Update project status**

Append to `docs/project-status.md`:

```markdown
## 阶段 6 规划：持久化与运行时可靠性（2026-06-26）

当前阶段进入生产化规划。第一块任务聚焦持久化与运行时可靠性，不接入真实支付、物流、LLM 或外部生产系统。

规划结果：

- 新增实施计划：`docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`。
- 阶段 6 的首要目标是把审批单、执行幂等键、审计事件和核心指标从进程内状态迁移到可替换持久化边界。
- 第一轮实现建议使用 SQLite-backed repository 验证行为，保持后续 PostgreSQL 切换路径。

下一步唯一任务：按实施计划执行 Task 1：Database Session and Schema Bootstrap。
```

- [x] **Step 4: Verify documentation diff**

```powershell
git diff -- docs/plan.md docs/decisions.md docs/project-status.md docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md
```

Expected: diff only contains planning and status documentation.

- [ ] **Step 5: Commit**

```powershell
git add docs/plan.md docs/decisions.md docs/project-status.md docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md
git commit -m "docs: plan persistence and runtime reliability"
```

---

## Self-Review Checklist

- Spec coverage: covers productionization first step from `docs/project-status.md`, specifically PostgreSQL path, persistence boundary, audit retention, idempotency, runtime health, and test gates.
- Deferred scope: real PostgreSQL service, Alembic migration files, Redis, Celery, pgvector, real LLM, real business adapters, and frontend UI changes remain outside this first implementation plan.
- Placeholder scan: no task uses vague implementation-only wording; each code task includes target files, test command, implementation shape, and expected result.
- Type consistency: `ApprovalRequest`, `ApprovalStatus`, `ObservabilityAuditEvent`, and SQLAlchemy records map directly to existing Pydantic schemas.
- Reliability focus: each stateful behavior has a restart/re-instantiation test before implementation.

## Completion Criteria

This phase slice is complete when:

- `backend/tests/test_persistence_database.py` passes.
- Approval requests and decisions survive service recreation.
- Controlled execution idempotency survives service recreation.
- Audit events and core metric increments survive store recreation.
- `/api/health` includes database status.
- Full backend `pytest` passes.
- `docs/project-status.md` records verification, residual risks, and the next single task.
