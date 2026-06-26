# PostgreSQL Migration Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the current ad hoc `Base.metadata.create_all` bootstrap path with an auditable migration boundary that can later target PostgreSQL without changing approval, execution, or observability business services.

**Architecture:** Keep `customer_agent.core.database` as the single runtime database boundary. Add Alembic migration files that mirror the existing SQLAlchemy models, then make application startup run migrations or fail clearly instead of silently creating schema in production mode.

**Tech Stack:** FastAPI, SQLAlchemy 2.x, Alembic, pytest, SQLite for local migration tests, future PostgreSQL through `CUSTOMER_AGENT_DATABASE_URL`.

---

## File Structure

- Modify: `backend/pyproject.toml` - add Alembic as a backend dependency.
- Create: `backend/alembic.ini` - Alembic configuration for local and CI migration commands.
- Create: `backend/migrations/env.py` - migration environment that imports `customer_agent.persistence.models.Base`.
- Create: `backend/migrations/versions/20260626_0001_runtime_persistence.py` - initial runtime persistence schema.
- Modify: `backend/src/customer_agent/core/database.py` - split test/local schema bootstrap from migration-oriented startup behavior.
- Modify: `backend/src/customer_agent/approval/service.py` and `backend/src/customer_agent/observability/store.py` - stop relying on import-time `initialize_database()` for production behavior.
- Create: `backend/tests/test_migrations.py` - verify migration creates the current runtime tables.
- Modify: `docs/decisions.md` - record why migrations become the production schema source of truth.
- Modify: `docs/project-status.md` - record task progress and verification.

## Task 1: Alembic Dependency and Configuration

**Files:**
- Modify: `backend/pyproject.toml`
- Create: `backend/alembic.ini`
- Create: `backend/migrations/env.py`

- [x] **Step 1: Write the failing migration smoke test**

Create `backend/tests/test_migrations.py`:

```python
from pathlib import Path


def test_alembic_configuration_exists() -> None:
    backend_root = Path(__file__).resolve().parents[1]

    assert (backend_root / "alembic.ini").exists()
    assert (backend_root / "migrations" / "env.py").exists()
```

- [x] **Step 2: Run test to verify it fails**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_migrations.py
Pop-Location
```

Expected: fail because `alembic.ini` and `migrations/env.py` do not exist.

- [x] **Step 3: Add Alembic dependency**

In `backend/pyproject.toml`, update dependencies:

```toml
dependencies = [
  "fastapi>=0.115,<1.0",
  "uvicorn[standard]>=0.34,<1.0",
  "pydantic>=2.10,<3.0",
  "pydantic-settings>=2.7,<3.0",
  "SQLAlchemy>=2.0,<3.0",
  "alembic>=1.14,<2.0",
  "httpx>=0.28,<1.0"
]
```

- [x] **Step 4: Add Alembic config**

Create `backend/alembic.ini`:

```ini
[alembic]
script_location = migrations
prepend_sys_path = src
path_separator = os

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

Create `backend/migrations/env.py`:

```python
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from customer_agent.core.config import get_settings
from customer_agent.persistence.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    return get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_database_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [x] **Step 5: Run test to verify it passes**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_migrations.py
Pop-Location
```

Expected: pass.

- [x] **Step 6: Commit**

```powershell
git add backend/pyproject.toml backend/alembic.ini backend/migrations/env.py backend/tests/test_migrations.py
git commit -m "Add Alembic migration scaffold"
```

## Task 2: Initial Runtime Persistence Migration

**Files:**
- Create: `backend/migrations/versions/20260626_0001_runtime_persistence.py`
- Modify: `backend/tests/test_migrations.py`

- [x] **Step 1: Extend the failing migration test**

Append to `backend/tests/test_migrations.py`:

```python
import subprocess

from sqlalchemy import create_engine, inspect


def test_alembic_upgrade_creates_runtime_tables(tmp_path) -> None:
    backend_root = Path(__file__).resolve().parents[1]
    database_url = f"sqlite:///{tmp_path / 'agent.db'}"

    result = subprocess.run(
        [".venv/Scripts/python.exe", "-m", "alembic", "upgrade", "head"],
        cwd=backend_root,
        env={"CUSTOMER_AGENT_DATABASE_URL": database_url, "PYTHONPATH": "src"},
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    tables = set(inspect(create_engine(database_url)).get_table_names())
    assert {
        "approval_requests",
        "controlled_execution_keys",
        "audit_events",
        "metric_events",
    }.issubset(tables)
```

- [x] **Step 2: Run test to verify it fails**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_migrations.py
Pop-Location
```

Expected: fail because there is no migration version.

- [x] **Step 3: Add initial migration**

Create `backend/migrations/versions/20260626_0001_runtime_persistence.py`:

```python
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260626_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "approval_requests",
        sa.Column("approval_id", sa.String(length=80), primary_key=True),
        sa.Column("trace_id", sa.String(length=80), nullable=False),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=False),
        sa.Column("resource_id", sa.String(length=120), nullable=False),
        sa.Column("tool_name", sa.String(length=120), nullable=False),
        sa.Column("args_masked_json", sa.Text(), nullable=False),
        sa.Column("policy_basis_json", sa.Text(), nullable=False),
        sa.Column("recommendation", sa.Text(), nullable=False),
        sa.Column("approval_status", sa.String(length=80), nullable=False),
        sa.Column("approver_id", sa.String(length=120), nullable=True),
        sa.Column("decision_comment", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_approval_requests_trace_id", "approval_requests", ["trace_id"])
    op.create_index("ix_approval_requests_conversation_id", "approval_requests", ["conversation_id"])
    op.create_index("ix_approval_requests_approval_status", "approval_requests", ["approval_status"])

    op.create_table(
        "controlled_execution_keys",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("idempotency_key", sa.String(length=180), nullable=False),
        sa.Column("approval_id", sa.String(length=80), nullable=False),
        sa.Column("tool_name", sa.String(length=120), nullable=False),
        sa.Column("trace_id", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_controlled_execution_keys_idempotency_key", "controlled_execution_keys", ["idempotency_key"], unique=True)
    op.create_index("ix_controlled_execution_keys_approval_id", "controlled_execution_keys", ["approval_id"])
    op.create_index("ix_controlled_execution_keys_trace_id", "controlled_execution_keys", ["trace_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("trace_id", sa.String(length=80), nullable=True),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("actor", sa.String(length=80), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=True),
        sa.Column("resource_id", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_events_conversation_id", "audit_events", ["conversation_id"])
    op.create_index("ix_audit_events_trace_id", "audit_events", ["trace_id"])
    op.create_index("ix_audit_events_action", "audit_events", ["action"])

    op.create_table(
        "metric_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("metric_name", sa.String(length=120), nullable=False),
        sa.Column("metric_value", sa.Integer(), nullable=False),
        sa.Column("source_key", sa.String(length=180), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("conversation_id", "metric_name", "source_key"),
    )
    op.create_index("ix_metric_events_conversation_id", "metric_events", ["conversation_id"])
    op.create_index("ix_metric_events_metric_name", "metric_events", ["metric_name"])


def downgrade() -> None:
    op.drop_index("ix_metric_events_metric_name", table_name="metric_events")
    op.drop_index("ix_metric_events_conversation_id", table_name="metric_events")
    op.drop_table("metric_events")
    op.drop_index("ix_audit_events_action", table_name="audit_events")
    op.drop_index("ix_audit_events_trace_id", table_name="audit_events")
    op.drop_index("ix_audit_events_conversation_id", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_controlled_execution_keys_trace_id", table_name="controlled_execution_keys")
    op.drop_index("ix_controlled_execution_keys_approval_id", table_name="controlled_execution_keys")
    op.drop_index("ix_controlled_execution_keys_idempotency_key", table_name="controlled_execution_keys")
    op.drop_table("controlled_execution_keys")
    op.drop_index("ix_approval_requests_approval_status", table_name="approval_requests")
    op.drop_index("ix_approval_requests_conversation_id", table_name="approval_requests")
    op.drop_index("ix_approval_requests_trace_id", table_name="approval_requests")
    op.drop_table("approval_requests")
```

- [x] **Step 4: Run migration test**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_migrations.py
Pop-Location
```

Expected: pass.

- [x] **Step 5: Commit**

```powershell
git add backend/migrations/versions/20260626_0001_runtime_persistence.py backend/tests/test_migrations.py
git commit -m "Add runtime persistence migration"
```

## Task 3: Startup Boundary and Health Regression

**Files:**
- Modify: `backend/src/customer_agent/core/database.py`
- Modify: `backend/src/customer_agent/approval/service.py`
- Modify: `backend/src/customer_agent/observability/store.py`
- Modify: `backend/tests/test_health.py`

- [x] **Step 1: Add regression expectation**

Append to `backend/tests/test_health.py`:

```python
def test_health_endpoint_exposes_database_status_shape() -> None:
    body = asyncio.run(request_health()).json()

    assert set(body["database"].keys()) == {"status"}
```

If `request_health` is currently nested inside the first test, move it to module scope:

```python
async def request_health() -> httpx.Response:
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get("/api/health")
```

- [x] **Step 2: Move schema bootstrap to an explicit function**

In `backend/src/customer_agent/core/database.py`, keep `initialize_database()` for tests and local SQLite fallback, but add:

```python
def initialize_local_database_if_needed() -> None:
    if get_settings().database_url.startswith("sqlite"):
        initialize_database()
```

- [x] **Step 3: Replace import-time bootstrap calls**

In `backend/src/customer_agent/approval/service.py`, replace:

```python
initialize_database()
approval_service = ApprovalService()
```

with:

```python
approval_service = ApprovalService()
```

In `backend/src/customer_agent/observability/store.py`, replace:

```python
initialize_database()
observability_store = ObservabilityStore()
```

with:

```python
observability_store = ObservabilityStore()
```

- [x] **Step 4: Add app startup bootstrap only for local SQLite**

In the FastAPI app creation path, call `initialize_local_database_if_needed()` during startup or app factory initialization. If the project keeps all routers in `backend/src/customer_agent/main.py`, use:

```python
from customer_agent.core.database import initialize_local_database_if_needed


def create_app() -> FastAPI:
    initialize_local_database_if_needed()
    app = FastAPI(title="Ecommerce Customer Agent")
    ...
    return app
```

- [x] **Step 5: Run backend tests**

Run:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest
Pop-Location
```

Expected: all backend tests pass.

- [x] **Step 6: Commit**

```powershell
git add backend/src/customer_agent/core/database.py backend/src/customer_agent/approval/service.py backend/src/customer_agent/observability/store.py backend/src/customer_agent/main.py backend/tests/test_health.py
git commit -m "Clarify database startup boundary"
```

## Task 4: Documentation and Status Closeout

**Files:**
- Modify: `docs/decisions.md`
- Modify: `docs/project-status.md`

- [x] **Step 1: Record migration decision**

Append to `docs/decisions.md`:

```markdown
## 11. Alembic migrations are the production schema source of truth

决策：`Base.metadata.create_all` 只保留为本地 SQLite MVP bootstrap 和测试辅助；进入 PostgreSQL 或任何长期运行环境时，schema 必须通过 Alembic migration 管理。

原因：审批、执行幂等、审计和指标都是可审计证据链。生产 schema 必须可版本化、可回滚、可审查，不能依赖应用导入时隐式建表。
```

- [x] **Step 2: Update project status**

In `docs/project-status.md`, add a section:

```markdown
## 阶段 7 Task 1：PostgreSQL Migration Readiness（2026-06-26）

阶段 7 的第一步已完成：Alembic migration 边界已建立，当前 runtime persistence schema 可以通过 migration 创建。

本轮验证：

- `backend/tests/test_migrations.py`：通过。
- 后端完整 `pytest`：通过。

下一步唯一任务：准备 PostgreSQL 驱动、连接池配置和部署环境变量策略；仍不接入真实支付、物流或 LLM。
```

- [x] **Step 3: Run docs self-check**

Run:

```powershell
git diff -- docs/decisions.md docs/project-status.md
```

Expected: status, risks, next step, and git diff state match.

- [x] **Step 4: Commit**

```powershell
git add docs/decisions.md docs/project-status.md
git commit -m "Document migration readiness status"
```

## Self-Review

- Spec coverage: The plan covers the current next productionization risk: moving from implicit schema bootstrap to auditable migrations before real PostgreSQL.
- Placeholder scan: No `TBD`, `TODO`, or open-ended “add tests” steps remain.
- Type consistency: The plan uses existing `Base`, `get_settings().database_url`, `initialize_database()`, and `create_app()` boundaries already present in the repo.
