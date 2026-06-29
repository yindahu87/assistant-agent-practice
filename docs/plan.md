# 工程计划

## 阶段 1：架构基础与需求固化

任务：

- 明确产品边界、风险边界、数据边界和不可逆操作边界。
- 建立后端 FastAPI、前端 React/Vite、mock 数据和基础测试。
- 定义 Tool Runtime、Approval、Memory、Observability 的模块边界。
- 补齐工程文档：产品说明、计划、状态、决策。

验收条件：

- `docs/product-spec.md`、`docs/plan.md`、`docs/project-status.md`、`docs/decisions.md` 存在且内容与当前实现一致。
- 后端和前端测试能运行。
- 前后端能本地启动。

## 阶段 2：售后退款闭环 MVP

任务：

- 用户输入问题后，后端识别 intent、金额、订单号和风险。
- 指定订单号时查询 mock 订单、支付、物流和政策。
- 低金额退款进入自动处理候选。
- 高金额退款创建 HITL Approval。
- 审批工作台支持审批人、意见、时间、结果记录。
- 审批通过后执行受控退款，审批拒绝后阻断执行。

验收条件：

- 低金额订单能显示 ready_to_execute。
- 高金额订单能显示 approval_pending。
- 批准后才能继续执行退款。
- 拒绝后执行接口返回阻断。
- Audit Trail 能看到审批与执行事件。

## 阶段 3：后端统一数据源与会话队列

任务：

- 增加 `/api/cases` 或 `/api/conversations`。
- 前端会话队列从后端 mock 数据加载。
- 切换会话时，聊天记录、订单证据、Tracing、Audit、Metrics 同步切换。
- 移除关键业务 UI 对前端硬编码 mock 的依赖。

验收条件：

- 刷新页面后会话队列来自后端接口。
- 切换队列项会加载对应后端状态。
- 前端只保留展示逻辑，不承担业务判断。

## 阶段 4：Guardrails、Memory、RAG 深化

任务：

- Input Guardrail：注入攻击、PII、威胁、法律风险拦截或脱敏。
- Output Guardrail：检查 PII 泄漏、越权承诺和政策冲突。
- Memory：区分 user_input、tool_result、agent_inference、human_approval、policy_source 的可信度。
- RAG：接入 mock 政策库检索，返回 policy_id、version、citation。

验收条件：

- 高风险输入不进入普通自动处理路径。
- 不可信来源不会写入长期事实。
- 回复中涉及政策时可追溯到政策版本。

## 阶段 5：Eval、Dashboard 与生产化预留

任务：

- 实现 Harness Eval case。
- 增加 dashboard 指标：request_count、intent_distribution、tool_success_rate、tool_blocked_rate、approval_pending_rate、handoff_rate、guardrail_blocked_rate、rag_hit_rate、latency、token_usage 等。
- 预留 PostgreSQL、pgvector、Redis、队列、文档解析、真实 LLM 接入位置。

验收条件：

- CI 可运行 Harness Eval。
- Dashboard 能展示核心指标。
- 关键指标异常能定位到工具、审批或模型输出问题。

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

## 阶段 7：PostgreSQL 迁移准备与 Schema 版本化

任务：

- 引入 Alembic migration 边界，让生产 schema 具备版本、审查和回滚路径。
- 将当前 runtime persistence schema 固化为初始 migration。
- 明确 `Base.metadata.create_all` 只用于本地 SQLite bootstrap 和测试辅助，不作为生产建表方式。
- 调整应用启动边界，避免业务模块 import 时隐式创建生产 schema。
- 为后续 PostgreSQL 驱动、连接池配置、部署环境变量和迁移演练留出明确入口。

验收条件：

- `alembic upgrade head` 能在本地 SQLite 测试库创建当前 runtime persistence 表。
- migration 创建的表与当前 `persistence.models` 的核心表一致。
- 后端完整 `pytest` 通过。
- `docs/project-status.md` 能查到阶段 7 当前任务、风险和下一步。

## 阶段 8：PostgreSQL 驱动、连接池与部署环境策略

任务：

- 选择 PostgreSQL Python 驱动，并明确同步 SQLAlchemy runtime 的依赖边界。
- 定义数据库连接池配置项，包括 pool size、overflow、timeout、recycle 和 pre-ping 策略。
- 定义部署环境变量策略，区分本地 SQLite、CI SQLite 和未来 PostgreSQL 环境。
- 明确凭证不进入仓库，生产数据库 URL 只通过环境变量或部署密钥注入。
- 设计非 SQLite 启动时的迁移检查与 fail-fast 策略，避免应用连接到未迁移 schema。
- 保留真实 PostgreSQL 接入、连接池调优和迁移演练为后续受控实现任务。

验收条件：

- `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md` 记录驱动、连接池、环境变量和迁移检查策略。
- `docs/decisions.md` 记录 PostgreSQL 接入前必须先冻结配置与凭证边界的决策。
- `docs/project-status.md` 能查到阶段 8 策略准备状态、风险和下一步唯一任务。
- 本阶段不接入真实支付、真实物流、真实 LLM，也不提交真实数据库凭证。
