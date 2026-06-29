# PostgreSQL Deployment Preparation

本文件记录 PostgreSQL 接入前的部署配置边界。当前项目仍默认使用 SQLite；本文件不是生产凭证清单，也不表示已经接入真实 PostgreSQL。

## Runtime Mode

本地 MVP 默认：

```text
CUSTOMER_AGENT_DATABASE_URL=sqlite:///./customer_agent.db
```

未来 PostgreSQL 环境示例形态：

```text
CUSTOMER_AGENT_DATABASE_URL=postgresql+psycopg://customer_agent:${PASSWORD}@${HOST}:${PORT}/${DATABASE}
```

规则：

- 真实 `PASSWORD`、`HOST`、`PORT`、`DATABASE` 不写入仓库。
- Staging / production 只能通过部署平台 secrets、环境变量或专用密钥管理系统注入。
- `.env`、数据库 dump、本地 SQLite runtime 数据和真实 DSN 不提交。

## Required Variables

| 变量 | 作用 | 本地默认 |
|---|---|---|
| `CUSTOMER_AGENT_DATABASE_URL` | 唯一数据库 URL 入口，用于区分 SQLite 和 PostgreSQL | `sqlite:///./customer_agent.db` |

## Pool Variables

| 变量 | 默认值 | 作用 |
|---|---:|---|
| `CUSTOMER_AGENT_DB_POOL_SIZE` | `5` | PostgreSQL steady-state 连接数 |
| `CUSTOMER_AGENT_DB_MAX_OVERFLOW` | `10` | 突发连接容量 |
| `CUSTOMER_AGENT_DB_POOL_TIMEOUT_SECONDS` | `30` | 连接池耗尽时的等待上限 |
| `CUSTOMER_AGENT_DB_POOL_RECYCLE_SECONDS` | `1800` | 旧连接回收周期 |
| `CUSTOMER_AGENT_DB_POOL_PRE_PING` | `true` | 连接取用前的存活检查 |

这些配置只应用于非 SQLite URL。SQLite 本地路径仍使用 `check_same_thread=False`，不使用 PostgreSQL 连接池参数。

## Local Integration Test Environment

本地真实 PostgreSQL 集成测试使用 opt-in Docker Compose 文件：

```text
backend/docker-compose.postgres-test.yml
```

该环境只用于本机集成测试，不是 staging 或 production 配置。Compose 文件中的账号密码是 disposable local-only 值，只能用于本地容器测试：

```text
POSTGRES_DB=customer_agent_test
POSTGRES_USER=customer_agent
POSTGRES_PASSWORD=customer_agent_local_only
CUSTOMER_AGENT_DATABASE_URL=postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test
```

使用 `55432:5432` 是为了降低与开发者本机默认 PostgreSQL `5432` 端口冲突的概率。该环境使用命名 volume `customer_agent_postgres_test_data`，重复启动时数据会保留；需要全新数据库时必须显式删除 volume。

启动与停止：

```powershell
Push-Location backend
docker compose -f docker-compose.postgres-test.yml up -d
docker compose -f docker-compose.postgres-test.yml ps
docker compose -f docker-compose.postgres-test.yml down
Pop-Location
```

离线检查 Compose 配置：

```powershell
Push-Location backend
docker compose -f docker-compose.postgres-test.yml config
Pop-Location
```

清理测试数据库 volume：

```powershell
Push-Location backend
docker compose -f docker-compose.postgres-test.yml down -v
Pop-Location
```

默认后端 `pytest` 不依赖该容器。只有未来显式设置 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` 并运行 PostgreSQL integration marker 时，才应该连接这个本地 PostgreSQL。

## Migration Order

未来 PostgreSQL 部署必须按以下顺序执行：

1. 安装后端依赖，确保 `psycopg[binary]` 可用。
2. 注入 `CUSTOMER_AGENT_DATABASE_URL` 和必要连接池变量。
3. 运行 `alembic upgrade head`。
4. 启动应用。
5. 应用启动时执行非 SQLite migration state check。

如果数据库 `alembic_version` 不等于 Alembic head，应用必须 fail-fast，不能继续处理审批、执行幂等、审计或指标事件。

## Verification Commands

本地 SQLite migration smoke test：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_migrations.py
Pop-Location
```

PostgreSQL 配置与启动边界测试：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_config.py tests/test_database_engine_config.py tests/test_database_migration_state.py tests/test_health.py
Pop-Location
```

## Failure Policy

非 SQLite 环境中，以下情况必须阻止应用启动：

- 数据库缺少 `alembic_version`。
- 数据库 revision 落后于 Alembic head。
- 数据库连接不可用。
- `psycopg` driver 未安装但 URL 使用 `postgresql+psycopg://`。

原因：审批单、执行幂等键、审计事件和指标事件是高风险动作证据链。未知 schema 会让证据链不可审查、不可回滚、不可可信。

## Current Limits

- 当前只有 opt-in 本地 Docker Compose PostgreSQL 测试环境，默认测试仍不依赖 Docker。
- 当前没有 CI service container。
- 当前连接池默认值是学习型 MVP 初始值，不是负载测试后的生产容量。
- 当前仍不接入真实支付、真实物流或真实 LLM。
- 完整后端 pytest 在当前 Windows 沙箱下可能被 pytest 临时目录权限问题阻塞。
