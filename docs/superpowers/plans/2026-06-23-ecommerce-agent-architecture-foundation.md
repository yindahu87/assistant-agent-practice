# 电商客服 Agent 架构基础实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 落实电商客服 Agent MVP 的架构基础：技术栈分层、模块边界、核心合约和测试骨架。

**Architecture:** MVP 使用纯 Python orchestrator、显式状态机和有界 Agent loop。Tool Runtime、Guardrails、HITL Approval、Memory、RAG、Tracing、Audit、Metrics、Eval 都是独立模块，通过 typed contract 连接。

**Tech Stack:** 中文技术栈详见 `docs/technology-stack.md`。第一阶段落地 Python 3.12+、FastAPI、Pydantic v2、SQLAlchemy 2.x、SQLite、pytest、ruff、React 19、TypeScript、Vite、pnpm、Vitest；后续预留 PostgreSQL、pgvector、Redis、Celery、Docling/Unstructured、Playwright、OpenTelemetry、Prometheus/Grafana。

---

## Scope Check

Spec 覆盖多个子系统。本计划只覆盖架构基础，故意不实现完整退款流程、完整 React UI、真实 LLM、真实支付/物流 adapter、Docker Compose 和完整 mock 数据集。PostgreSQL、pgvector、Redis、Celery、文档解析和 Playwright 会进入后续阶段计划，而不是在第一阶段一次性装满。

## 技术栈决策

完整技术栈使用中文文档维护：`docs/technology-stack.md`。

第一阶段直接落地：

- 后端运行时使用 bundled Python 3.12.13，不使用 shell 里的 Python 3.9.13。
- API 使用 FastAPI；路由层只做 HTTP 适配，业务决策放在 service/runtime/orchestrator 模块。
- 数据访问使用 SQLAlchemy 2.x；本地先用 SQLite，代码通过 repository/service 边界预留 PostgreSQL 切换。
- Agent loop 使用自研 Python bounded loop，不在 MVP 引入 LangGraph。
- RAG 第一阶段使用关键词检索或 SQLite FTS，但保留 Retriever 接口、citation 字段和版本字段。
- 测试第一阶段落地 pytest、FastAPI TestClient/httpx、ruff、Vitest。
- 前端第一阶段只做 React + Vite shell，不提前引入复杂组件库。

后续阶段接入：

- PostgreSQL 作为生产主数据库，承载订单、退款、审批、审计、指标和 eval 结果。
- PostgreSQL + pgvector 作为优先向量检索方案；当知识库规模明显增长后再评估独立向量数据库。
- Redis 用于会话短缓存、限流、幂等快速检查和指标聚合。
- Celery + Redis/RabbitMQ 用于文档解析、embedding 生成、批量 eval、告警任务和过期审批扫描。
- Docling 或 Unstructured 用于文档解析；PDF 场景可用 pypdf/PyMuPDF 辅助。
- Playwright 用于关键业务流 E2E：退款成功、转人工、审批通过/拒绝、审计页。
- OpenTelemetry、Prometheus、Grafana、结构化日志作为生产可观测增强。

## Target File Structure

```text
backend/
  pyproject.toml
  src/customer_agent/
    main.py
    api/health.py
    core/config.py
    core/database.py
    domain/enums.py
    domain/ids.py
    orchestrator/loop.py
    orchestrator/state.py
    guardrails/input.py
    guardrails/output.py
    tool_runtime/registry.py
    tool_runtime/runtime.py
    tool_runtime/schemas.py
    approval/schemas.py
    approval/service.py
    memory/policies.py
    memory/schemas.py
    rag/schemas.py
    rag/retriever.py
    observability/audit.py
    observability/metrics.py
    observability/tracing.py
    evals/schemas.py
  tests/
frontend/
  package.json
  src/App.tsx
  src/api/client.ts
docs/architecture.md
docs/technology-stack.md
docs/testing-strategy.md
```

## Module Boundaries

- `orchestrator`: decides next action, never executes tools directly.
- `tool_runtime`: only module that executes tools; enforces registered, allowed, valid args, approval, idempotency, execute handler, audit.
- `approval`: owns HITL approval requests and decisions.
- `guardrails`: returns structured input/output safety decisions.
- `memory`: owns source trust, promotion rules, and prompt injection policy.
- `rag`: retrieves policy evidence; never makes final refund decisions.
- `observability`: trace spans, audit events, metric events.
- `api`: route layer only.

---

### Task 1: Backend Tooling and App Shell

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/src/customer_agent/main.py`
- Create: `backend/src/customer_agent/api/health.py`
- Create: `backend/src/customer_agent/core/config.py`
- Test: `backend/tests/test_health.py`

- [ ] **Step 1: Create directories**

Run:

```powershell
New-Item -ItemType Directory -Force -Path 'backend/src/customer_agent/api','backend/src/customer_agent/core','backend/tests' | Out-Null
New-Item -ItemType File -Force -Path 'backend/src/customer_agent/__init__.py','backend/src/customer_agent/api/__init__.py','backend/src/customer_agent/core/__init__.py' | Out-Null
```

Expected: package folders exist.

- [ ] **Step 2: Write `backend/pyproject.toml`**

```toml
[project]
name = "ecommerce-customer-agent-backend"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
  "fastapi>=0.115,<1.0",
  "uvicorn[standard]>=0.34,<1.0",
  "pydantic>=2.10,<3.0",
  "pydantic-settings>=2.7,<3.0",
  "SQLAlchemy>=2.0,<3.0",
  "httpx>=0.28,<1.0"
]

[project.optional-dependencies]
dev = ["pytest>=8.3,<9.0", "ruff>=0.8,<1.0"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
addopts = "-q"

[tool.ruff]
line-length = 100
target-version = "py312"
```

- [ ] **Step 3: Write failing health test**

Create `backend/tests/test_health.py`:

```python
from fastapi.testclient import TestClient
from customer_agent.main import create_app


def test_health_endpoint_returns_status() -> None:
    client = TestClient(create_app())
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"service": "ecommerce-customer-agent", "status": "ok", "environment": "test"}
```

- [ ] **Step 4: Run failing test**

Run:

```powershell
Push-Location backend
pytest tests/test_health.py -q
Pop-Location
```

Expected: FAIL before implementation.

- [ ] **Step 5: Implement config, router, app**

Create `backend/src/customer_agent/core/config.py`:

```python
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    service_name: str = "ecommerce-customer-agent"
    environment: str = "test"
    database_url: str = "sqlite:///./customer_agent.db"
    model_config = SettingsConfigDict(env_prefix="CUSTOMER_AGENT_", extra="ignore")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
```

Create `backend/src/customer_agent/api/health.py`:

```python
from fastapi import APIRouter
from customer_agent.core.config import get_settings

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    settings = get_settings()
    return {"service": settings.service_name, "status": "ok", "environment": settings.environment}
```

Create `backend/src/customer_agent/main.py`:

```python
from fastapi import FastAPI
from customer_agent.api.health import router as health_router
from customer_agent.core.config import get_settings


def create_app() -> FastAPI:
    app = FastAPI(title=get_settings().service_name)
    app.include_router(health_router)
    return app


app = create_app()
```

- [ ] **Step 6: Run passing test and commit**

Run:

```powershell
Push-Location backend
pytest tests/test_health.py -q
Pop-Location
git add backend
git commit -m "feat: add backend app shell"
```

Expected: PASS and commit succeeds.

---

### Task 2: Domain Contracts

**Files:**
- Create: `backend/src/customer_agent/domain/enums.py`
- Create: `backend/src/customer_agent/domain/ids.py`
- Test: `backend/tests/test_domain_contracts.py`

- [ ] **Step 1: Create package and failing tests**

Run:

```powershell
New-Item -ItemType Directory -Force -Path 'backend/src/customer_agent/domain' | Out-Null
New-Item -ItemType File -Force -Path 'backend/src/customer_agent/domain/__init__.py' | Out-Null
```

Create `backend/tests/test_domain_contracts.py`:

```python
from customer_agent.domain.enums import ApprovalStatus, Intent, MemorySourceType, ToolRiskLevel
from customer_agent.domain.ids import new_id


def test_external_enum_values_are_stable() -> None:
    assert Intent.REFUND_REQUEST.value == "refund_request"
    assert ToolRiskLevel.HIGH.value == "high"
    assert ApprovalStatus.APPROVAL_SCOPE_MISMATCH.value == "approval_scope_mismatch"
    assert MemorySourceType.AGENT_INFERENCE.value == "agent_inference"


def test_new_id_uses_prefix() -> None:
    value = new_id("trace")
    assert value.startswith("trace_")
    assert len(value) > 20
```

Run:

```powershell
Push-Location backend
pytest tests/test_domain_contracts.py -q
Pop-Location
```

Expected: FAIL before implementation.

- [ ] **Step 2: Implement domain contracts**

Create `backend/src/customer_agent/domain/enums.py`:

```python
from enum import StrEnum


class Intent(StrEnum):
    REFUND_REQUEST = "refund_request"
    ORDER_QUERY = "order_query"
    LOGISTICS_TRACKING = "logistics_tracking"
    COMPLAINT = "complaint"
    UNKNOWN = "unknown"


class ToolRiskLevel(StrEnum):
    READ = "read"
    LOW = "low"
    HIGH = "high"
    FORBIDDEN = "forbidden"


class ApprovalStatus(StrEnum):
    APPROVAL_NOT_REQUIRED = "approval_not_required"
    APPROVAL_REQUIRED = "approval_required"
    APPROVAL_PENDING = "approval_pending"
    APPROVAL_APPROVED = "approval_approved"
    APPROVAL_REJECTED = "approval_rejected"
    APPROVAL_EXPIRED = "approval_expired"
    APPROVAL_SCOPE_MISMATCH = "approval_scope_mismatch"


class MemorySourceType(StrEnum):
    USER_INPUT = "user_input"
    TOOL_RESULT = "tool_result"
    AGENT_INFERENCE = "agent_inference"
    HUMAN_APPROVAL = "human_approval"
    POLICY_SOURCE = "policy_source"


class MemoryScope(StrEnum):
    EPHEMERAL = "ephemeral"
    SESSION = "session"
    CASE = "case"
    LONG_TERM = "long_term"
```

Create `backend/src/customer_agent/domain/ids.py`:

```python
from secrets import token_urlsafe


def new_id(prefix: str) -> str:
    clean = prefix.strip().lower().replace("-", "_")
    if not clean:
        raise ValueError("prefix must not be empty")
    return f"{clean}_{token_urlsafe(16)}"
```

- [ ] **Step 3: Run test and commit**

Run:

```powershell
Push-Location backend
pytest tests/test_domain_contracts.py -q
Pop-Location
git add backend/src/customer_agent/domain backend/tests/test_domain_contracts.py
git commit -m "feat: add domain contracts"
```

Expected: PASS and commit succeeds.

---

### Task 3: Tool Runtime Contract

**Files:**
- Create: `backend/src/customer_agent/tool_runtime/registry.py`
- Create: `backend/src/customer_agent/tool_runtime/runtime.py`
- Create: `backend/src/customer_agent/tool_runtime/schemas.py`
- Test: `backend/tests/test_tool_runtime_contract.py`

- [ ] **Step 1: Create failing test**

Create `backend/tests/test_tool_runtime_contract.py`:

```python
from customer_agent.domain.enums import ApprovalStatus, Intent, ToolRiskLevel
from customer_agent.tool_runtime.registry import ToolDefinition, ToolRegistry
from customer_agent.tool_runtime.runtime import ToolRuntime
from customer_agent.tool_runtime.schemas import ToolCallRequest


def test_unknown_tool_is_blocked() -> None:
    result = ToolRuntime(ToolRegistry()).run(ToolCallRequest(trace_id="trace_1", intent=Intent.REFUND_REQUEST, tool_name="missing", args={}, allowed_tools={"get_order"}))
    assert result.status == "blocked"
    assert result.block_reason == "tool_not_registered"


def test_high_risk_tool_requires_approval() -> None:
    registry = ToolRegistry()
    registry.register(ToolDefinition("issue_coupon", ToolRiskLevel.HIGH, {"customer_id"}, False, True))
    request = ToolCallRequest(trace_id="trace_1", intent=Intent.COMPLAINT, tool_name="issue_coupon", args={"customer_id": "cus_1"}, allowed_tools={"issue_coupon"}, approval_status=ApprovalStatus.APPROVAL_PENDING)
    result = ToolRuntime(registry).run(request)
    assert result.status == "blocked"
    assert result.block_reason == "approval_required"
```

Run:

```powershell
Push-Location backend
pytest tests/test_tool_runtime_contract.py -q
Pop-Location
```

Expected: FAIL before implementation.

- [ ] **Step 2: Implement Tool Runtime contract**

Create `backend/src/customer_agent/tool_runtime/schemas.py`:

```python
from typing import Any
from pydantic import BaseModel, Field
from customer_agent.domain.enums import ApprovalStatus, Intent


class ToolCallRequest(BaseModel):
    trace_id: str
    intent: Intent
    tool_name: str
    args: dict[str, Any]
    allowed_tools: set[str] = Field(default_factory=set)
    user_confirmed: bool = False
    approval_status: ApprovalStatus = ApprovalStatus.APPROVAL_NOT_REQUIRED
    idempotency_key: str | None = None


class ToolCallResult(BaseModel):
    status: str
    tool_name: str
    block_reason: str | None = None
    audit_required: bool = True
```

Create `backend/src/customer_agent/tool_runtime/registry.py`:

```python
from dataclasses import dataclass
from customer_agent.domain.enums import ToolRiskLevel


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    risk_level: ToolRiskLevel
    required_args: set[str]
    requires_user_confirmation: bool
    requires_human_approval: bool


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, definition: ToolDefinition) -> None:
        self._tools[definition.name] = definition

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)
```

Create `backend/src/customer_agent/tool_runtime/runtime.py`:

```python
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.tool_runtime.registry import ToolRegistry
from customer_agent.tool_runtime.schemas import ToolCallRequest, ToolCallResult


class ToolRuntime:
    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def run(self, request: ToolCallRequest) -> ToolCallResult:
        definition = self._registry.get(request.tool_name)
        if definition is None:
            return self._blocked(request, "tool_not_registered")
        if request.tool_name not in request.allowed_tools:
            return self._blocked(request, "tool_not_allowed_for_intent")
        if definition.required_args.difference(request.args.keys()):
            return self._blocked(request, "invalid_args")
        if definition.requires_user_confirmation and not request.user_confirmed:
            return self._blocked(request, "user_confirmation_required")
        if definition.requires_human_approval and request.approval_status != ApprovalStatus.APPROVAL_APPROVED:
            return self._blocked(request, "approval_required")
        return ToolCallResult(status="ready_to_execute", tool_name=request.tool_name)

    def _blocked(self, request: ToolCallRequest, reason: str) -> ToolCallResult:
        return ToolCallResult(status="blocked", tool_name=request.tool_name, block_reason=reason)
```

- [ ] **Step 3: Run test and commit**

Run:

```powershell
Push-Location backend
pytest tests/test_tool_runtime_contract.py -q
Pop-Location
git add backend/src/customer_agent/tool_runtime backend/tests/test_tool_runtime_contract.py
git commit -m "feat: add tool runtime contract"
```

Expected: PASS and commit succeeds.

---

### Task 4: Approval and Memory Contracts

**Files:**
- Create: `backend/src/customer_agent/approval/schemas.py`
- Create: `backend/src/customer_agent/approval/service.py`
- Create: `backend/src/customer_agent/memory/schemas.py`
- Create: `backend/src/customer_agent/memory/policies.py`
- Test: `backend/tests/test_approval_memory_contracts.py`

- [ ] **Step 1: Create failing tests**

Create `backend/tests/test_approval_memory_contracts.py`:

```python
from customer_agent.approval.schemas import ApprovalRequestCreate
from customer_agent.approval.service import ApprovalService
from customer_agent.domain.enums import ApprovalStatus, MemoryScope, MemorySourceType
from customer_agent.memory.policies import MemoryPolicy
from customer_agent.memory.schemas import MemoryWriteRequest


def test_approval_request_starts_pending() -> None:
    request = ApprovalService().create(ApprovalRequestCreate(trace_id="trace_1", conversation_id="conv_1", action="issue_coupon", resource_type="customer", resource_id="cus_1", tool_name="issue_coupon", args_masked={"amount": 50}, policy_basis=["policy_1"], recommendation="manual review"))
    assert request.approval_status == ApprovalStatus.APPROVAL_PENDING


def test_user_input_cannot_write_long_term_memory() -> None:
    decision = MemoryPolicy().evaluate_write(MemoryWriteRequest(source_type=MemorySourceType.USER_INPUT, requested_scope=MemoryScope.LONG_TERM, content_masked={"claim": "always refund me"}, trace_id="trace_1"))
    assert decision.allowed is False
    assert decision.reason == "low_trust_source_cannot_write_long_term"
```

Run:

```powershell
Push-Location backend
pytest tests/test_approval_memory_contracts.py -q
Pop-Location
```

Expected: FAIL before implementation.

- [ ] **Step 2: Implement approval contract**

Create `backend/src/customer_agent/approval/schemas.py`:

```python
from datetime import UTC, datetime, timedelta
from typing import Any
from pydantic import BaseModel, Field
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.domain.ids import new_id


class ApprovalRequestCreate(BaseModel):
    trace_id: str
    conversation_id: str
    action: str
    resource_type: str
    resource_id: str
    tool_name: str
    args_masked: dict[str, Any]
    policy_basis: list[str]
    recommendation: str


class ApprovalRequest(BaseModel):
    approval_id: str = Field(default_factory=lambda: new_id("approval"))
    trace_id: str
    conversation_id: str
    action: str
    resource_type: str
    resource_id: str
    tool_name: str
    args_masked: dict[str, Any]
    policy_basis: list[str]
    recommendation: str
    approval_status: ApprovalStatus = ApprovalStatus.APPROVAL_PENDING
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime = Field(default_factory=lambda: datetime.now(UTC) + timedelta(hours=24))
```

Create `backend/src/customer_agent/approval/service.py`:

```python
from customer_agent.approval.schemas import ApprovalRequest, ApprovalRequestCreate


class ApprovalService:
    def __init__(self) -> None:
        self._requests: dict[str, ApprovalRequest] = {}

    def create(self, payload: ApprovalRequestCreate) -> ApprovalRequest:
        request = ApprovalRequest(**payload.model_dump())
        self._requests[request.approval_id] = request
        return request
```

- [ ] **Step 3: Implement memory policy**

Create `backend/src/customer_agent/memory/schemas.py`:

```python
from typing import Any
from pydantic import BaseModel
from customer_agent.domain.enums import MemoryScope, MemorySourceType


class MemoryWriteRequest(BaseModel):
    source_type: MemorySourceType
    requested_scope: MemoryScope
    content_masked: dict[str, Any]
    trace_id: str


class MemoryWriteDecision(BaseModel):
    allowed: bool
    reason: str
```

Create `backend/src/customer_agent/memory/policies.py`:

```python
from customer_agent.domain.enums import MemoryScope, MemorySourceType
from customer_agent.memory.schemas import MemoryWriteDecision, MemoryWriteRequest


class MemoryPolicy:
    def evaluate_write(self, request: MemoryWriteRequest) -> MemoryWriteDecision:
        if request.requested_scope == MemoryScope.LONG_TERM and request.source_type in {MemorySourceType.USER_INPUT, MemorySourceType.AGENT_INFERENCE}:
            return MemoryWriteDecision(allowed=False, reason="low_trust_source_cannot_write_long_term")
        return MemoryWriteDecision(allowed=True, reason="allowed")
```

- [ ] **Step 4: Run test and commit**

Run:

```powershell
Push-Location backend
pytest tests/test_approval_memory_contracts.py -q
Pop-Location
git add backend/src/customer_agent/approval backend/src/customer_agent/memory backend/tests/test_approval_memory_contracts.py
git commit -m "feat: add approval and memory contracts"
```

Expected: PASS and commit succeeds.

---

### Task 5: Architecture Documentation

**Files:**
- Create: `docs/architecture.md`
- Verify: `docs/technology-stack.md`
- Verify: `docs/testing-strategy.md`

- [ ] **Step 1: Verify Chinese technology stack document**

Run:

```powershell
Test-Path 'docs\technology-stack.md'
```

Expected: `True`. If false, create `docs/technology-stack.md` from this repository's current technology stack document before continuing.

- [ ] **Step 2: Verify testing strategy document**

Run:

```powershell
Test-Path 'docs\testing-strategy.md'
```

Expected: `True`. If false, create `docs/testing-strategy.md` from this repository's current testing strategy document before continuing.

- [ ] **Step 3: Write architecture overview**

Create `docs/architecture.md`:

```markdown
# Ecommerce Customer Service Agent Architecture

## Purpose

This project is a production-oriented learning MVP for an ecommerce customer service Agent. The first workflow is auditable, controllable low-value refund handling.

## Backend Modules

- `api`: FastAPI route layer.
- `orchestrator`: bounded Agent loop and state transitions.
- `tool_runtime`: registered, allowed, valid args, approval, idempotency, execute handler, audit.
- `approval`: HITL approval requests and decisions.
- `guardrails`: input and output policy checks.
- `memory`: source trust, write policy, prompt injection policy.
- `rag`: policy retrieval and citation evidence.
- `observability`: trace spans, audit events, metric events.
- `evals`: Harness Eval and future Model Quality Eval schemas.

## Runtime Rule

The model cannot execute tools. It may request a tool call, and Tool Runtime decides whether that call is registered, allowed, valid, approved, idempotent, executable, and auditable.

## Technology Stack

The Chinese technology stack decision matrix lives in `docs/technology-stack.md` and separates MVP dependencies from production enhancements.

## Testing Strategy

The test and eval strategy lives in `docs/testing-strategy.md` and separates Harness Eval, Model Quality Eval, and Production Monitoring.
```

- [ ] **Step 4: Verify and commit**

Run:

```powershell
Test-Path 'docs\architecture.md'
git add docs/architecture.md docs/technology-stack.md docs/testing-strategy.md
git commit -m "docs: add architecture overview"
```

Expected: `True` and commit succeeds.

---

### Task 6: Frontend Shell Contract

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/api/client.ts`

- [ ] **Step 1: Create frontend shell files**

Run:

```powershell
New-Item -ItemType Directory -Force -Path 'frontend/src/api' | Out-Null
```

Create `frontend/package.json`:

```json
{
  "name": "ecommerce-customer-agent-frontend",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "scripts": {"dev": "vite", "build": "tsc -b && vite build", "test": "vitest run"},
  "dependencies": {"@vitejs/plugin-react": "^5.0.0", "vite": "^8.1.0", "typescript": "^5.9.0", "react": "^19.0.0", "react-dom": "^19.0.0"},
  "devDependencies": {"vitest": "^4.0.0", "@types/react": "^19.0.0", "@types/react-dom": "^19.0.0"}
}
```

Create `frontend/src/App.tsx`:

```tsx
export function App() {
  return <main><h1>Customer Agent Console</h1></main>;
}
```

Create `frontend/src/api/client.ts`:

```ts
export type HealthResponse = { service: string; status: string; environment: string };

export async function getHealth(): Promise<HealthResponse> {
  const response = await fetch('/api/health');
  if (!response.ok) throw new Error(`Health check failed with status ${response.status}`);
  return response.json() as Promise<HealthResponse>;
}
```

- [ ] **Step 2: Install/build or record network failure, then commit**

Run:

```powershell
Push-Location frontend
& 'C:\Users\51322\.cache\codex-runtimes\codex-primary-runtime\dependencies\bin\pnpm.cmd' install
& 'C:\Users\51322\.cache\codex-runtimes\codex-primary-runtime\dependencies\bin\pnpm.cmd' build
Pop-Location
git add frontend
git commit -m "feat: add frontend shell contract"
```

Expected: build exits 0. If dependency download is unavailable, record the failure and verify file structure before committing.

---

## Self-Review Checklist

- Spec coverage: this plan covers Chinese technical stack layering, module boundaries, Tool Runtime, HITL Approval, Memory anti-pollution, app shell, and architecture docs.
- Deferred to separate plans: refund workflow, full mock dataset, RAG corpus, Guardrail implementation, dashboard UI, Eval runner, and Docker Compose.
- Red-flag scan target: plan must not contain unfinished-work markers or vague implementation instructions.
- Type consistency: enums in Task 2 are used by Tool Runtime, Approval, and Memory tasks.
- Verification: backend tasks start with failing pytest and end with passing pytest.

## Completion Criteria

The architecture foundation is complete when:

- Health, domain, Tool Runtime, Approval, and Memory tests pass.
- Frontend shell builds or a dependency download failure is recorded.
- `docs/architecture.md` exists and matches module boundaries.
- `docs/technology-stack.md` exists and explains the Chinese layered tech stack.
- `docs/testing-strategy.md` exists and explains test layers, eval gates, and commands.
- Git history contains scoped commits for each task.
