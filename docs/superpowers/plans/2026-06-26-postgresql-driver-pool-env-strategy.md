# PostgreSQL Driver, Pool, and Environment Strategy

## Goal

Prepare the next implementation stage for PostgreSQL without connecting to a real PostgreSQL instance yet. This strategy defines the dependency boundary, connection pool settings, deployment environment variables, credential handling, and migration checks that must be implemented before the app can safely run against PostgreSQL.

## Non-goals

- Do not connect to a real PostgreSQL database in this task.
- Do not add real payment, logistics, account, or LLM integrations.
- Do not commit database credentials, DSNs, `.env` files, dumps, or local SQLite runtime data.
- Do not replace the current SQLite local bootstrap used for MVP development and tests.

## Driver Strategy

Use SQLAlchemy's synchronous engine path for the current FastAPI service and add a PostgreSQL DBAPI driver only when implementation begins.

Preferred driver:

- `psycopg[binary]` for local learning and MVP deployment readiness.

Reasoning:

- The current repository uses synchronous SQLAlchemy `Engine`, `Session`, and `sessionmaker`.
- Switching to async database access would require broader repository and service changes that are not justified by the current MVP scope.
- Keeping one SQLAlchemy runtime boundary lets approval, controlled execution, audit, and metrics repositories continue to work without business-layer rewrites.

Implementation guardrail:

- The future dependency change belongs in `backend/pyproject.toml`.
- The future runtime code should keep database URL handling inside `customer_agent.core.database` and `customer_agent.core.config`.

## Environment Variables

All database runtime configuration should use the existing `CUSTOMER_AGENT_` prefix.

Required:

- `CUSTOMER_AGENT_DATABASE_URL`: database URL. Defaults to `sqlite:///./customer_agent.db` for local MVP mode.

Future PostgreSQL example shape:

```text
CUSTOMER_AGENT_DATABASE_URL=postgresql+psycopg://customer_agent:${PASSWORD}@${HOST}:${PORT}/${DATABASE}
```

Optional connection pool variables:

- `CUSTOMER_AGENT_DB_POOL_SIZE`: default `5`.
- `CUSTOMER_AGENT_DB_MAX_OVERFLOW`: default `10`.
- `CUSTOMER_AGENT_DB_POOL_TIMEOUT_SECONDS`: default `30`.
- `CUSTOMER_AGENT_DB_POOL_RECYCLE_SECONDS`: default `1800`.
- `CUSTOMER_AGENT_DB_POOL_PRE_PING`: default `true`.

Deployment rules:

- Local development may keep SQLite as the default.
- CI should keep using isolated SQLite unless a dedicated PostgreSQL service is explicitly added.
- Staging and production must inject `CUSTOMER_AGENT_DATABASE_URL` through deployment secrets or environment configuration.
- Secrets must not be documented with real values in repository files.

## Connection Pool Strategy

SQLite should keep its current lightweight local behavior.

PostgreSQL should use SQLAlchemy QueuePool defaults controlled by explicit settings:

- `pool_size`: steady open connections for the service process.
- `max_overflow`: temporary burst connections above the steady pool.
- `pool_timeout`: fail requests instead of hanging indefinitely when the pool is exhausted.
- `pool_recycle`: rotate old connections to reduce stale connection risk.
- `pool_pre_ping`: validate connections before use so stale pooled connections fail early and recover cleanly.

Initial values are intentionally conservative because this MVP has a small API surface and no background worker fleet yet.

## Migration and Startup Strategy

SQLite behavior:

- Keep `initialize_local_database_if_needed()` for local MVP bootstrap and tests.
- Continue using `Base.metadata.create_all` only for SQLite local bootstrap.

PostgreSQL behavior:

- Never call `Base.metadata.create_all` for PostgreSQL.
- Require Alembic migrations to be applied before serving traffic.
- Add a startup check that detects non-SQLite URLs and verifies the database is at Alembic `head`.
- If the schema is missing or behind `head`, fail fast with a clear startup error.

Reasoning:

- Approval records, idempotency keys, audit events, and metric events are the system's evidence chain.
- Running against an unknown schema can silently corrupt approval or audit semantics.

## Implementation Plan

Task 1: Add PostgreSQL configuration fields without changing runtime behavior. Completed on 2026-06-26.

- Add typed settings for pool size, overflow, timeout, recycle, and pre-ping.
- Add tests that verify defaults and environment overrides.
- Keep SQLite as the default database URL.

Task 2: Add PostgreSQL driver dependency and engine branch. Completed on 2026-06-26.

- Add `psycopg[binary]` to backend dependencies.
- Update `create_engine_for_url()` to apply pool settings only for non-SQLite URLs.
- Preserve `check_same_thread=False` only for SQLite.

Task 3: Add migration state check for non-SQLite startup. Completed on 2026-06-26.

- Implement an Alembic head/current comparison helper.
- Call it during app startup only when `CUSTOMER_AGENT_DATABASE_URL` is non-SQLite.
- Fail fast when the database is not migrated.

Task 4: Add deployment documentation and status closeout. Completed on 2026-06-26.

- Document required environment variables and secret handling.
- Record verification commands and known risks in `docs/project-status.md`.

## Verification Strategy

Minimum verification for the next implementation stage:

- Backend targeted config tests.
- Backend database engine construction tests for SQLite and PostgreSQL URL shapes.
- Migration check tests using SQLite where possible and mocked Alembic state for non-SQLite behavior.
- `backend/tests/test_migrations.py`.
- Full backend `pytest` when the Windows temp directory permission issue is not blocking.

## Open Risks

- No real PostgreSQL service is currently provisioned for integration tests.
- Connection pool defaults are initial learning-MVP values, not production load-tested values.
- Startup migration checks exist for non-SQLite URLs, but they have not been verified against a real PostgreSQL service.
- Credentials and deployment secret management depend on the eventual deployment platform.
