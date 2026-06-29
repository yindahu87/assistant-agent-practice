# PostgreSQL Integration Test Environment Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Define the first real PostgreSQL integration testing path without making Docker, external credentials, or PostgreSQL availability mandatory for the default test suite.

**Architecture:** Keep SQLite and mocked Alembic state tests as the default local and CI gate. Add an opt-in real PostgreSQL lane backed first by local Docker Compose, then promote the same contract to CI service containers once the repository has an explicit CI workflow.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic, pytest, psycopg, PostgreSQL 16 container, Docker Compose, optional future GitHub Actions service container.

---

## Decision

Use local Docker Compose as the first real PostgreSQL integration test environment.

CI service container support is deferred until the repository has a checked-in CI workflow. Mocked URL and Alembic state tests remain the default gate because they are deterministic, fast, and do not require Docker or network access.

## Why This Path

Local Docker Compose is the narrowest useful step toward real PostgreSQL because it verifies the same DBAPI driver, SQLAlchemy engine branch, Alembic migrations, startup schema check, and repository persistence behavior against a real PostgreSQL server.

CI service containers are the right long-term gate, but adding them before an explicit CI workflow would mix two decisions: how to run CI and how to test PostgreSQL. Keeping CI deferred avoids introducing a workflow file before the project has settled its CI platform.

Continuing with only mocked URL / Alembic state tests is no longer sufficient as the only strategy because phase 8 has already added PostgreSQL driver, pool, and migration readiness boundaries. Those boundaries need at least one real database verification lane before PostgreSQL can be considered deployment-ready.

## Non-Goals

- Do not commit real database credentials, DSNs, dumps, or `.env` files.
- Do not make Docker required for `pytest`.
- Do not connect to production, staging, cloud, or shared PostgreSQL instances.
- Do not add real payment, logistics, account, or LLM integrations.
- Do not tune production pool sizes from this local test environment.

## Environment Shape

The local integration environment should use disposable credentials that are safe to document because they only work inside the local container network:

```text
POSTGRES_DB=customer_agent_test
POSTGRES_USER=customer_agent
POSTGRES_PASSWORD=customer_agent_local_only
CUSTOMER_AGENT_DATABASE_URL=postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test
```

The exposed port should be `55432`, not the default `5432`, to reduce conflicts with a developer's existing local PostgreSQL service.

## Test Contract

The first real PostgreSQL test lane should prove these behaviors:

- `alembic upgrade head` creates the runtime persistence schema on PostgreSQL.
- `create_app()` starts successfully after migrations are applied.
- `create_app()` fails fast before migrations are applied.
- Approval, controlled execution idempotency, audit events, and metric events can be persisted and read back through the existing repository/service boundaries.
- Default `pytest` still passes without Docker or PostgreSQL.

## Implementation Tasks

### Task 1: Add Opt-In Local PostgreSQL Test Environment

**Files:**

- Create: `backend/docker-compose.postgres-test.yml`
- Modify: `docs/postgresql-deployment.md`
- Modify: `docs/project-status.md`

- [x] Add a local-only PostgreSQL 16 service named `postgres-test`.
- [x] Use port `55432:5432`.
- [x] Use a named Docker volume so repeated local runs are stable, and document the command to remove the volume when a clean database is needed.
- [x] Document that this file is for local integration testing only and must not contain production credentials.

Verification command:

```powershell
Push-Location backend
docker compose -f docker-compose.postgres-test.yml up -d
docker compose -f docker-compose.postgres-test.yml ps
docker compose -f docker-compose.postgres-test.yml down
Pop-Location
```

Expected result: PostgreSQL container starts, reports healthy or running, then stops cleanly.

### Task 2: Add PostgreSQL Integration Test Marker and Skip Behavior

**Files:**

- Modify: `backend/pyproject.toml`
- Create: `backend/tests/test_postgresql_integration.py`

- [x] Add a `postgres_integration` pytest marker.
- [x] Add tests that skip unless `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` is set.
- [x] Keep the default backend `pytest` path independent from Docker.
- [x] Verify the skip behavior locally without starting PostgreSQL.

Verification command:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py
Pop-Location
```

Expected result when the URL is not set: tests are skipped, not failed.

### Task 3: Verify Real PostgreSQL Migration and Startup Readiness

**Files:**

- Modify: `backend/tests/test_postgresql_integration.py`
- Modify: `docs/postgresql-deployment.md`
- Modify: `docs/project-status.md`

- [x] Use `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` only inside opt-in tests.
- [x] Run `alembic upgrade head` against the Docker PostgreSQL database.
- [x] Assert the current revision equals Alembic head.
- [x] Assert `create_app()` starts when the schema is migrated.
- [x] Assert `create_app()` fails fast against a fresh unmigrated PostgreSQL database or an intentionally cleared schema.

Verification command:

```powershell
Push-Location backend
$env:PYTHONPATH='src'
$env:CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL='postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test'
.venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py -m postgres_integration
Pop-Location
```

Expected result with Docker PostgreSQL running: integration tests pass.

### Task 4: CI Service Container Follow-Up Plan

**Files:**

- Modify: `docs/testing-strategy.md`
- Modify: `docs/project-status.md`

- [ ] Record the CI service container target as a follow-up, not part of the default local Docker implementation.
- [ ] Define the future CI gate: run normal backend tests first, then run PostgreSQL integration tests only in jobs that provide a PostgreSQL service.
- [ ] Keep production secrets out of CI examples.

## Self-Review

- Spec coverage: The plan chooses between local Docker, CI service container, and continuing mocked-only tests. It selects local Docker first, defers CI service containers, and keeps mocked tests as the default gate.
- Placeholder scan: The plan contains concrete decisions, paths, commands, and expected outcomes.
- Boundary check: The plan does not introduce real payment, logistics, LLM, cloud database credentials, or mandatory Docker dependency for normal tests.
