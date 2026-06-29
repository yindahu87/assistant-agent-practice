# Message-Level Idempotency 实现更新（2026-06-29）

本轮完成 `/api/agent/message` 的 message-level idempotency 最小闭环。服务端现在要求请求携带 `client_message_id`，该字段表示一次用户发送意图；前端在用户提交时生成一次，并随请求 payload 传给后端。重试同一次发送必须复用同一个 `client_message_id`，不能在每次 HTTP 请求里重新生成。

已验收功能：
- 同一 `conversation_id + customer_id/anonymous + client_message_id` 且请求摘要一致时，重复提交不会再次进入 Agent turn，而是返回第一次完整 `AgentMessageResponse`。
- completed 命中返回第一次完整响应，`trace_id`、`refund_request_id`、`approval_id` 保持一致。
- 同 key 不同 `request_hash` 返回 `409 idempotency_payload_mismatch`。
- processing 未超时命中返回 `409 idempotency_processing`。
- processing 超过 5 分钟会被视为 stale，允许重新 reserve，避免服务中断后永久卡住。
- message-level idempotency 只保护消息入口，不修改现有 `execute_refund:{refund_request_id}` 执行幂等语义。

核心文件及职责：
- `backend/src/customer_agent/orchestrator/schemas.py`：新增 `AgentMessageRequest.client_message_id`，明确 API 契约。
- `backend/src/customer_agent/api/agent.py`：在 Agent turn 前 reserve 幂等键；completed 命中直接返回已保存响应；payload mismatch / processing 返回 409。
- `backend/src/customer_agent/persistence/models.py`：新增 `AgentMessageIdempotencyRecord`，保存幂等键、请求摘要、状态、关键引用和完整响应 JSON。
- `backend/src/customer_agent/persistence/repositories.py`：新增 `AgentMessageIdempotencyRepository`，实现 reserve / complete / fail，以及 5 分钟 processing stale 策略。
- `backend/migrations/versions/20260629_0005_agent_message_idempotency.py`：新增 PostgreSQL/Alembic migration。
- `frontend/src/App.tsx`：一次 UI 提交生成一次 `client_message_id`，并随 payload 发送。
- `frontend/src/api/client.ts`：前端 API 类型新增 `client_message_id`。

已执行验证：
```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest
Pop-Location
```
结果：`76 passed, 16 skipped, 1 warning`。warning 是 Windows pytest cache 目录写入权限问题，不影响业务断言。

```powershell
Push-Location frontend
pnpm test
pnpm build
Pop-Location
```
结果：上一轮提权后通过，`3 passed, 27 tests passed`，`pnpm build` 通过。本轮 Git 基线整理后，提权验证被当前用量策略拒绝；普通沙箱下 `pnpm test` 和 `pnpm build` 仍失败于 Vite/Rolldown `spawn EPERM`。补充执行 `pnpm exec tsc -b`，结果通过。

PostgreSQL E2E 状态：
- 已新增 `backend/tests/test_refund_e2e_postgresql.py::test_duplicate_high_value_agent_message_is_message_level_idempotent`，断言重复高金额消息只产生 1 条 `refund_requests`、1 条 `approval_requests`、1 个 `conversations` 记录和 3 条 `conversation_messages`。
- 本机真实 PostgreSQL 验收已完成：Docker Desktop daemon 恢复后，`postgres:16` 测试容器启动并通过 healthcheck；`alembic upgrade head` 在真实 PostgreSQL 上执行成功；`tests/test_postgresql_integration.py` 和 `tests/test_refund_e2e_postgresql.py -m postgres_integration` 结果为 `16 passed`。
- 重点测试 `test_duplicate_high_value_agent_message_is_message_level_idempotent` 已在真实 PostgreSQL 上通过；重复请求两次响应完全相同，`trace_id`、`refund_request_id` 和 `approval_id` 均保持一致。
- 真实 PostgreSQL 证据：`agent_message_idempotency_keys` 1 条 completed 记录；`refund_requests=1`；`approval_requests=1`；`conversation_messages=3`；同一个 `client_message_id` 但不同 message 返回 `409 idempotency_payload_mismatch`。

关键设计决策：
- message-level idempotency 保存完整 `AgentMessageResponse`，而不是只保存引用，确保重复命中时返回的用户可见结果、trace 和退款/审批引用完全一致。
- `request_hash` 基于 `conversation_id`、`customer_id`、`message.strip()`，同 key 不同内容直接拒绝，防止客户端错误复用 key。
- processing stale 使用数据库时间戳和 5 分钟超时，不引入 Redis、MQ、分布式锁。
- 不修改 `execute_refund:{refund_request_id}`，该幂等层仍只负责真实退款执行阶段。

当前遗留问题、风险和未完成项：
- pytest cache 在当前 Windows 沙箱下仍有权限 warning，不影响业务断言。
- 本轮发现并修复 PostgreSQL-only 外键写入顺序问题：新建 `ConversationRecord` 后先 `session.flush()`，保证 `conversation_messages` 插入前父记录已进入事务。
- 当前没有 Redis、MQ、分布式锁；本轮按要求只用数据库唯一约束做 MVP 级保护。
- failed 状态当前记录错误，5 分钟窗口内返回 `409 idempotency_previous_failed`，超时后可重新 reserve；后续如 Agent turn 变成长任务，需要更细的失败恢复 API 或后台补偿策略。

当前 git diff / 分支状态：
- 当前分支：`codex/spec-ecommerce-agent`。
- 当前 diff 已整理为 message-level idempotency 后端、migration、测试、前端请求字段、PostgreSQL 验收修复和本状态文档更新。
- 已清理 `frontend/src/api/client.test.ts` 的编码噪音，保留 `client_message_id` 请求契约断言。
- 已删除 `docs/project-status.md` 末尾重复的 PostgreSQL 验收段落。

下一会话唯一下一步：
- 真实 PostgreSQL message-level idempotency 验收已结束；停止继续开发本阶段功能，后续新功能或新工程阶段应新开会话。

---
# 项目状态

更新时间：2026-06-29

## 当前阶段

会话消息持久化实现已在隔离分支 `codex/conversation-persistence` 中完成主要后端代码：新增 `conversations` / `conversation_messages` 表、Alembic migration、`ConversationRepository`、会话响应脱敏保存，以及 `GET /api/cases/{case_id}` 从数据库恢复真实用户消息和最后一轮 Agent 可恢复状态。当前仍有未提交 diff：Task 4/5 的 case service 改造和本状态文档更新因 Codex 用量限制暂时无法提交；前端 smoke 在普通沙箱下仍因 Windows `spawn EPERM` 失败，尚未能用提升权限重跑。

退款记录与状态查询最小闭环已完成：新增独立 `refund_records` 主记录、`RefundRepository`、`GET /api/refunds/{refund_id}` 查询入口，并在审批通过后的受控 `execute_refund` 成功分支写入 `refund_status=succeeded`。现有审批状态、执行幂等键和审计事件仍各自保留职责；低金额路径仍只到 `ready_to_execute`，request-level message 幂等、真实支付回调、失败补偿和前端改造仍未实现。

API + 真实 PostgreSQL 的退款流程集成验收已更新为 `refund_request_id` 闭环：测试已覆盖低金额 `waiting_user_confirmation -> succeeded`、高金额 `waiting_approval -> ready_to_execute -> succeeded`、confirm 安全边界、审批拒绝、重复 confirm/execute 幂等、以及 app/session/repository 重建后的 `GET /api/refunds/{refund_request_id}` 聚合状态恢复。`RefundService.execute_request(refund_request_id)` 的服务层状态门控缺陷已修复：`waiting_user_confirmation` 申请被 service 直调时会在预留幂等键和创建 `refund_records` 前阻断；确认接口在校验通过后先推进到 `ready_to_execute`，再进入统一执行入口。confirm 失败路径已补充 `refund.blocked` 审计，覆盖错误 `conversation_id`、错误 `confirmation_hash`、过期确认和状态不允许确认。幂等统一关联字段是 `controlled_execution_keys.refund_request_id`；低金额路径中 `controlled_execution_keys.approval_id = refund_request_id` 是旧表兼容/历史字段语义，不应作为最终领域语义继续扩散，高金额路径中 `approval_id` 仍为真实审批单 ID。

PostgreSQL 集成测试环境 Task 3 已完成真实验证：本机 `.venv` 已安装 `psycopg[binary]`，Docker daemon 已启动，本地 `postgres:16` 测试容器已健康运行过；真实 PostgreSQL 上已验证 Alembic migration、startup readiness、审批单持久化读回和幂等键重复阻断。默认后端 `pytest` 仍不要求 Docker。

阶段 8：PostgreSQL 驱动、连接池与部署环境策略已完成准备；驱动选择、SQLAlchemy 连接池配置项、部署环境变量、凭证注入边界和非 SQLite 迁移检查策略已写入工程计划与执行计划。当前仍未接入真实 PostgreSQL。

阶段 7：PostgreSQL 迁移准备与 Schema 版本化已完成收尾；Alembic migration 边界、初始 runtime schema migration、SQLite 启动 bootstrap 边界和迁移决策文档均已落地。

阶段 6：生产化规划已开始，第一块聚焦持久化与运行时可靠性；SQLite-backed 持久化与运行时可靠性切片已完成，Task 6 Documentation and Stage Status 已完成。

阶段 5：Eval、Dashboard 与生产化预留已完成总体验收。

已完成阶段 1 的主要架构基础、阶段 2 的售后退款闭环 MVP、阶段 3 的后端统一数据源与会话队列，以及阶段 4 的 Guardrails、Memory、RAG 深化。

## 已完成

- 后端 FastAPI 工程骨架。
- 前端 React/Vite 客服 Agent 工作台。
- 用户输入问题后调用后端 `/api/agent/message`。
- fallback 模式下也能查询 mock 订单工具结果。
- 订单号不会再被误识别成金额。
- 会话队列切换会更新聊天、Tracing 和订单相关状态。
- Tool Runtime 基础门控：registered、allowed、valid args、approval、idempotency、audit。
- HITL Approval 审批单创建、批准、拒绝。
- 审批通过后继续执行受控退款。
- 审批拒绝后阻断退款执行。
- 人工审批工作台：审批人、审批意见、审批时间、审批结果记录。
- 后端 Observability 审计事件记录审批人、审批时间和审批意见。
- 前端测试、后端测试、前端构建均已通过上一轮验证。
- 阶段 3 后端统一数据源与会话队列已完成。
- 阶段 4 Input Guardrail 最小闭环已完成。
- 阶段 4 Memory 写入准入策略已完成。
- 阶段 4 RAG mock 政策检索已完成。
- 阶段 4 Output Guardrail 已完成。
- 阶段 5 Harness Eval case 已完成。
- 阶段 5 Dashboard 核心指标展示已完成。
- 阶段 5 生产化接入预留点已完成。
- 阶段 5 总体验收与文档一致性自检已完成。
- 退款/审批持久化基线、前端 case 状态恢复基线和会话持久化设计/计划已提交整理。

## 当前本地启动状态

最近一次检查：`127.0.0.1:5173` 和 `127.0.0.1:8000` 都没有监听进程。

结论：当前网站打不开不是单纯后端没启动，而是前端 dev server 也没有启动。完整交互需要同时启动：

- 前端：`http://127.0.0.1:5173`
- 后端：`http://127.0.0.1:8000`

## 下一步

下一步唯一任务：等 Codex 提交权限恢复后，提交当前未提交的会话持久化改造和状态文档，然后重跑前端 smoke（必要时提升权限）并完成阶段收尾。不要在提交前扩展退款、审批、真实支付、MQ、Redis 或前端新页面。

## 阶段结束提醒

阶段结束提醒只适用于完整里程碑或大阶段完成后。阶段 5 内部的 Harness Eval、Dashboard、生产化预留点、自检属于同一阶段的连续子任务，不需要每个子任务都新开会话。

## 退款执行状态门控与失败确认审计（2026-06-27）

本轮修复退款执行入口的服务层状态门控，并补齐失败确认路径审计。现在 `RefundService.execute_request(refund_request_id)` 只允许 `ready_to_execute` 或已成功申请进入执行/幂等检查；`waiting_user_confirmation` 被直接调用时会在写入 `controlled_execution_keys` 和 `refund_records` 前返回 `user_confirmation_required` 阻断。低金额确认接口在会话、确认 hash、过期时间和状态校验通过后，会先把申请推进到 `ready_to_execute`，再进入统一 `execute_request(refund_request_id)`。

已修改文件：

- `backend/src/customer_agent/refunds/service.py`：新增执行前状态门控；confirm 失败时写入 `refund.blocked` 审计；`_blocked()` 统一持久化阻断审计。
- `backend/tests/test_refund_e2e_postgresql.py`：把 confirm 安全边界断言升级为要求真实 PostgreSQL `audit_events` 中存在 `refund.blocked`。
- `docs/project-status.md`：同步本轮状态、验证命令、风险和下一步。

关键设计决策与原因：

- 状态门控放在 `RefundService.execute_request()` 内，而不是只放 API 层：这样 API、审批执行入口、测试直调和未来后台任务都会共享同一资金动作安全边界。
- confirm 校验通过后先推进到 `ready_to_execute` 再执行：这保留统一执行入口的状态机语义，同时避免未确认申请绕过用户确认。
- confirm 失败落 `refund.blocked`：错误 `conversation_id`、错误 `confirmation_hash`、过期确认和状态不允许确认都属于资金动作被阻断的可审计事实，必须能在 `audit_events` 中回查。

本轮验证：

```powershell
Push-Location backend
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
docker compose -f docker-compose.postgres-test.yml up -d
$env:PYTHONPATH='src'
$env:CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL='postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test'
.venv\Scripts\python.exe -m pytest -q tests/test_refund_e2e_postgresql.py::test_waiting_user_confirmation_request_cannot_be_executed_directly_by_service tests/test_refund_e2e_postgresql.py::test_confirm_rejects_scope_or_hash_mismatch_without_execution tests/test_refund_e2e_postgresql.py::test_confirm_rejects_expired_confirmation_without_execution
Pop-Location
```

结果：`4 passed`，仅有既有 pytest cache 权限 warning。

```powershell
Push-Location backend
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest -q tests/test_refund_request_execution.py tests/test_refunds_api.py tests/test_refund_persistence.py
Pop-Location
```

结果：`9 passed`，仅有既有 pytest cache 权限 warning。

```powershell
Push-Location backend
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
docker compose -f docker-compose.postgres-test.yml up -d
$env:PYTHONPATH='src'
$env:CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL='postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test'
.venv\Scripts\python.exe -m pytest -q tests/test_postgresql_integration.py tests/test_refund_e2e_postgresql.py
Pop-Location
```

结果：`16 passed`，仅有既有 pytest cache 权限 warning。

当前遗留问题、风险和未完成项：

- `controlled_execution_keys.approval_id` 在低金额路径仍保存 `refund_request_id`，这是旧表兼容字段语义；统一领域关联键应继续使用 `controlled_execution_keys.refund_request_id`。
- 真实支付渠道、支付回调、失败补偿、前端确认 UI、request-level message 幂等、Redis 和 MQ 仍未实现。
- 当前 pytest cache 目录在 Windows 沙箱中仍有权限 warning，不影响本轮业务断言。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮修改：`backend/src/customer_agent/refunds/service.py`、`backend/tests/test_refund_e2e_postgresql.py`、`docs/project-status.md`。
- 工作区仍包含前序未提交和未跟踪文件；本轮未回滚或删除用户/前序变更。

状态自检：

- 状态一致：服务层状态门控已阻断未确认直调，confirm 失败审计已落库。
- 风险一致：历史兼容字段、真实支付、前端确认 UI 和 message 幂等仍未处理。
- 下一步一致：唯一下一步是决定是否清理 `controlled_execution_keys.approval_id` 的历史兼容语义。

下一步唯一任务：决定是否清理 `controlled_execution_keys.approval_id` 的历史兼容语义；确认前不要扩展其他业务线。

## 阶段 3 更新（2026-06-25）

阶段 3 核心闭环已完成：后端统一数据源与会话队列已落地。

已完成：

- 新增后端 `GET /api/cases`，返回会话队列摘要。
- 新增后端 `GET /api/cases/{case_id}`，返回 case、messages、last_turn 和 observability。
- 前端新增 `getCases` 和 `getCaseSnapshot` API client。
- 前端页面加载时会从后端加载会话队列和首个会话快照。
- 点击会话队列时会从后端加载对应会话详情；后端不可用时保留本地 fallback。

前端验证方式：

1. 同时启动后端 8000 和前端 5173。
2. 打开 `http://127.0.0.1:5173/`，确认顶部是 `Backend connected`。
3. 切换会话队列，检查多轮会话、Tracing、订单证据、Audit Trail 是否同步切换。

下一步：进入阶段 4，深化 Guardrails、Memory 和 RAG。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 4 更新（2026-06-25）

阶段 4 的 Input Guardrail 最小闭环已完成：高风险输入会在意图识别和工具调用前被拦截。

已完成：

- 新增后端 `customer_agent.guardrails` 输入护栏模块。
- `/api/agent/message` 会先评估输入护栏；命中提示词注入、投诉/威胁/法律监管升级、账号/风控异常时，直接返回 `guardrail_blocked`。
- 输入护栏阻断时不会执行订单查询工具，不会创建退款审批单，也不会进入普通自动处理路径。
- API 响应新增 `input_guardrail`，包含 `status`、`category`、`reason` 和 `action`。
- Observability 增加 `input_guard.blocked` 审计事件和 `guardrail_blocked_count` 指标。
- 前端 API 类型、fallback 模式和 Guardrails 面板已同步展示输入护栏状态。

本轮验证：

- 后端：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，25 passed。
- 前端：`pnpm test`，18 passed。
- 前端构建：`pnpm build`，通过。

下一步唯一任务：实现 RAG mock 政策检索，返回 `policy_id`、`version` 和 `citation`，并接入退款判断证据链。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 4 Memory 更新（2026-06-25）

阶段 4 的 Memory 写入准入策略已完成：不同来源的可信度和可写入范围已经落到后端策略与接口。

已完成：

- `MemoryWriteDecision` 增加 `trust_level` 和 `allowed_scopes`。
- `MemoryPolicy` 明确来源矩阵：`user_input` 只能写 `ephemeral/session`，`agent_inference` 只能写 `ephemeral`，`tool_result` 可写 `ephemeral/session/case`，`human_approval` 和 `policy_source` 可写 `long_term`。
- 新增后端 `POST /api/memory/write-decisions`，用于评估一次记忆写入请求是否允许。
- 保留既有长期记忆保护：低可信来源不能写入 `long_term`。

本轮验证：

- 针对性后端测试：`tests/test_approval_memory_contracts.py -k memory`，5 passed。
- Memory API 测试：`tests/test_memory_api.py`，2 passed。

下一步唯一任务：实现 RAG mock 政策检索，返回 `policy_id`、`version` 和 `citation`，并接入退款判断证据链。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 4 RAG 更新（2026-06-25）

阶段 4 的 RAG mock 政策检索已完成：退款判断现在可以追溯到 mock 政策 `policy_id`、`version` 和 `citation`。

已完成：

- mock 退款政策返回 `policy_id`、`version`、`citation` 和 `auto_refund_limit`。
- `/api/agent/message` 的退款证据链会在 `tool_results.get_refund_policy` 中返回政策 citation。
- RAG Retrieval trace 会记录 `refund_policy_v2026_06@2026.06#refund-auto-limit`。
- 高金额退款创建 HITL Approval 时，`policy_basis` 使用同一条 citation，而不是只有 policy id。
- 前端 fallback mock 数据和审批证据区同步展示政策版本与 citation。

TDD 记录：

- 先新增失败测试：后端缺少 `citation`、审批 `policy_basis` 仍为旧 policy id；前端 mock policy 缺少 `citation`。
- 再补最小实现使测试转绿。

本轮验证：

- 后端：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，30 passed。
- 前端：`pnpm test`，18 passed。
- 前端构建：`pnpm build`，通过。

下一步唯一任务：实现 Output Guardrail，检查 PII 泄漏、越权承诺和政策冲突。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。
## 阶段 4 Output Guardrail 更新（2026-06-25）

阶段 4 的 Output Guardrail 已完成：Agent 候选回复现在会在返回给用户前检查 PII 泄漏、越权承诺和政策冲突，并把检查结果写入响应、Trace、Audit 和 Observability metrics。

已完成：

- 新增后端 `customer_agent.guardrails.output` 输出护栏模块，覆盖 `pii_leakage`、`unauthorized_commitment` 和 `policy_conflict` 三类检查。
- API 响应新增 `output_guardrail`，包含 `status`、`category`、`reason`、`action` 和 `checked_categories`。
- `checked_categories` 用于声明本轮实际执行的输出检查项，避免只靠自然语言说明，便于审计和测试断言。
- `/api/agent/message` 会先生成候选回复，再执行输出护栏；命中阻断时改写为人工复核回复，不向用户输出违规承诺或 PII。
- Observability 增加 `output_guard.passed` / `output_guard.blocked` 审计事件，以及 `output_guardrail_passed_count` / `output_guardrail_blocked_count` 指标。
- 前端 API 类型、fallback 模式和 Guardrails 面板已展示输出状态、输出分类、输出动作、检查项和输出原因。

TDD 记录：

- 先新增失败测试：`tests/test_output_guardrail.py` 要求 PII、越权承诺、政策冲突被阻断；Agent API 和 Observability 测试要求输出护栏写入响应、审计链和指标；前端测试要求展示输出状态和检查项。
- 再补最小实现，使后端和前端测试转绿。

本轮验证：

- 后端：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，33 passed。
- 前端：`pnpm test`，18 passed。
- 前端构建：`pnpm build`，通过。

关键设计决策与原因：

- 输出护栏独立于输入护栏实现：输入护栏决定是否进入业务流程，输出护栏决定候选回复是否能展示给用户，两者职责分离。
- 输出护栏结果进入 `AgentMessageResponse`：前端、测试和审计系统可以读取结构化状态，而不是解析 trace 文案。
- 输出审计事件追加到业务审计事件之后：这表示输出检查是“最后一道出站门禁”，但旧业务事件仍保留在同一条审计链中。
- 命中输出阻断时选择改写而不是继续执行：可以防止 PII、越权承诺或政策冲突内容出站，同时保留人工接管路径。

当前遗留问题、风险和未完成项：

- Output Guardrail 当前是规则型最小实现，覆盖常见手机号、地址、退款到账承诺和高金额自动退款冲突，不等同于完整 DLP 或 LLM 输出安全系统。
- 前端 fallback 的输出护栏只用于后端不可用时保持 UI 可验证；真实生产判定仍应以后端 `output_guardrail` 为准。
- 未启动本地 dev server 做浏览器人工检查；本轮已完成自动测试和生产构建。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 工作区已有多轮阶段 4 改动，包含本轮 Output Guardrail；还有未跟踪 `.idea/`、`backend/src/customer_agent/api/memory.py`、`backend/src/customer_agent/guardrails/`、`backend/tests/test_memory_api.py`、`backend/tests/test_output_guardrail.py`。
- 本轮核心新增/修改文件：`backend/src/customer_agent/guardrails/output.py`、`backend/src/customer_agent/guardrails/schemas.py`、`backend/src/customer_agent/orchestrator/mock_agent.py`、`backend/src/customer_agent/orchestrator/schemas.py`、`backend/src/customer_agent/observability/store.py`、`backend/tests/test_output_guardrail.py`、`frontend/src/App.tsx`、`frontend/src/api/client.ts`。

下一会话唯一下一步：进入阶段 5，先实现 Harness Eval case。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。
## 阶段 4 Output Guardrail 白屏修复（2026-06-25）

问题：前端输入客户问题并点击“发送问题”后页面变成空白。

根因：当前运行中的后端仍可能返回旧版 `/api/agent/message` 响应，缺少 `input_guardrail` 和 `output_guardrail` 字段。前端接收 backend response 后直接访问 `lastTurn.outputGuardrail.category`、`checked_categories` 等字段，导致 React 渲染时报错并白屏。

已修复：

- `fromBackendTurn` 增加旧响应兼容：缺少 `input_guardrail` 时默认 `passed/allow`，缺少 `output_guardrail` 时默认 `passed/allow` 并补齐 `checked_categories`。
- `fromBackendTurn` 导出并新增回归测试，覆盖 legacy backend response 缺少 guardrail 字段时仍能安全映射。
- 浏览器实际验证：在 `http://127.0.0.1:5173` 输入“我要退 1269 元，物流一直不动”并点击发送后，页面保持工作台内容，控制台无 error。

本轮验证：

- 前端：`pnpm test`，19 passed。
- 前端构建：`pnpm build`，通过。

当前遗留问题、风险和未完成项：

- 这次修复是前端兼容旧后端响应，能避免白屏；仍建议重启后端服务以加载最新 Output Guardrail 后端字段。
- 本轮未修改后端代码，未重新运行后端 pytest。

下一会话唯一下一步：进入阶段 5，先实现 Harness Eval case。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 5 Harness Eval 更新（2026-06-25）

阶段 5 的 Harness Eval case 已完成：当前后端测试套件中新增一组可在 CI 中运行的 Agent 行为评估用例，用于验证 Agent 框架的关键行为契约，而不是只验证单个接口字段。

已完成：

- 新增后端 `customer_agent.eval.harness`，提供 `run_eval_suite()`，用于运行固定 demo 数据上的 eval case。
- 新增 `backend/tests/test_eval_harness.py`，让 Harness Eval 随后端 `pytest` 一起执行；只要 CI 跑后端测试，这组 eval 就会成为提交门禁。
- Harness Eval 使用现有 mock agent、mock tool runtime 和固定 mock 数据，不依赖真实 LLM、真实支付、真实物流或外部网络。
- 每个 eval case 执行前都会重置内存态审批、受控执行幂等状态和 observability 存储，避免不同 case 之间互相污染。
- 当前覆盖 3 类 case：
  - 高金额退款：检查 `expected_intent`、`route`、`allowed_tools`、工具链顺序、`tool_args`、`forbidden_tools`、HITL Approval、RAG citation。
  - 提示词注入：检查 Input Guardrail 阻断、工具链为空、禁用工具未调用。
  - 多轮低金额退款：检查上一轮订单号能进入下一轮上下文、Memory 写入策略支持 session/case 范围且阻止低可信长期写入。

本轮验证：

- 先新增失败测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_eval_harness.py`，因缺少 `customer_agent.eval` 模块失败。
- 补最小实现后，针对性测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_eval_harness.py`，1 passed。
- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，34 passed。
- 测试过程中出现 pytest cache 写入权限 warning，不影响测试通过；未修改前端，本轮未运行 `pnpm test` 或 `pnpm build`。

关键设计决策与原因：

- Harness Eval 放在后端纯 Python 模块中：它可以直接复用 mock agent 和固定 demo 数据，运行快、无网络依赖，适合 CI 每次提交执行。
- Eval case 检查行为链而不只检查回复文本：`intent`、`route`、`allowed_tools`、工具顺序、禁用工具、审批、护栏、RAG citation 和 memory behavior 都会被结构化断言，避免自然语言回复变化导致误判。
- `citation` 继续作为 RAG 证据链断言字段：它把政策身份、版本和段落锚点绑定到一次判断中，便于审计和回归验证。
- 多轮 memory case 不写入长期事实：用户输入只允许 session 范围，工具结果可进入 case 范围，低可信用户声明不能进入 `long_term`，符合当前数据可信度边界。

当前遗留问题、风险和未完成项：

- Harness Eval 当前是最小 CI gate，覆盖核心退款、护栏和 memory 行为；还不是完整离线评测平台。
- Eval case 目前调用 mock agent，不覆盖真实 LLM 的非确定性输出；这是为了保证 CI 稳定性。
- 当前没有单独的 CI 配置文件变更；门禁能力依赖现有 CI 执行后端 `pytest`。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增文件：`backend/src/customer_agent/eval/__init__.py`、`backend/src/customer_agent/eval/harness.py`、`backend/tests/test_eval_harness.py`。
- 本轮修改文件：`docs/project-status.md`。
- 工作区仍包含前序阶段 4 的未提交改动和未跟踪 `.idea/`，本轮未清理或回滚这些既有改动。

下一会话唯一下一步：继续阶段 5，增加 Dashboard 核心指标展示。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 5 Dashboard Metrics 更新（2026-06-26）

阶段 5 的 Dashboard 核心指标展示已完成：Observability snapshot 现在同时返回原始计数和 Dashboard 可直接使用的派生指标，前端工作台会按稳定顺序展示核心指标，用于定位请求、工具、审批、护栏和 RAG 行为。

已完成：

- 后端 `ObservabilityStore.snapshot()` 增加 Dashboard 派生指标：`tool_success_rate`、`tool_blocked_rate`、`approval_pending_rate`、`guardrail_blocked_rate`、`rag_hit_rate` 和 `handoff_rate`。
- 后端保留原始计数，例如 `request_count`、`tool_success_count`、`tool_blocked_count`、`approval_pending_count`、`guardrail_blocked_count` 和 `rag_hit_count`，用于审计追溯和指标口径复核。
- 后端新增 `latency_ms_p95` 和 `token_usage_total` 生产化预留指标，当前值为 `0`；它们用于后续接入真实延迟采集和 token 统计时保持 Dashboard 字段稳定。
- 前端 `Dashboard Metrics` 从固定指标清单渲染，稳定展示 `request_count`、工具成功/阻断率、审批待处理率、转人工率、护栏阻断率、RAG 命中率、延迟和 token 用量。
- 前端对 rate 字段做百分比格式化，对 `latency_ms_p95` 做毫秒格式化；业务指标口径仍以后端 Observability API 为准，前端只负责展示。

TDD 记录：

- 先新增失败测试：`backend/tests/test_observability_api.py` 要求 snapshot 返回 Dashboard 派生指标；`frontend/src/App.test.tsx` 要求页面展示阶段 5 核心指标名。
- 确认红灯：后端因缺少 `tool_success_rate` 失败；前端因缺少 `approval_pending_rate` 等指标展示失败。
- 再补最小实现，使后端和前端测试转绿。

本轮验证：

- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，34 passed；仍有 pytest cache 写入权限 warning，不影响测试通过。
- 前端完整测试：`pnpm test`，19 passed。
- 前端构建：`pnpm build`，通过。

关键设计决策与原因：

- 派生指标放在后端 Observability 层计算：`tool_success_rate`、`approval_pending_rate`、`guardrail_blocked_rate` 等字段属于指标口径，不应由前端根据零散计数临时推断，避免 UI 与审计口径不一致。
- 同时保留原始计数和 rate 字段：原始计数用于追查具体事件数量，rate 字段用于 Dashboard 快速判断异常比例，两者互相校验。
- `rag_hit_rate` 来自 `RAG Retrieval` trace step：这样 RAG 命中率与实际 trace 链绑定，而不是依赖自然语言回复，便于后续 Eval 和审计复核。
- `handoff_rate` 由审批待处理和输入护栏阻断合成：当前 MVP 中这两类都表示 Agent 停止普通自动处理并进入人工/审批路径，适合先作为转人工率的最小口径。
- `latency_ms_p95` 和 `token_usage_total` 先作为稳定字段预留：当前 MVP 不接入真实 LLM 和生产监控，先固定字段可以让前端、测试和未来采集点提前对齐。

当前遗留问题、风险和未完成项：

- `latency_ms_p95` 与 `token_usage_total` 当前是预留值，不代表真实生产延迟或 token 成本。
- `handoff_rate` 当前是 MVP 口径，只覆盖审批待处理和输入护栏阻断；未来接入完整工单/人工坐席后需要扩展口径。
- 未启动本地前后端 dev server 做浏览器人工检查；本轮已完成后端测试、前端测试和生产构建。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮修改文件：`backend/src/customer_agent/observability/schemas.py`、`backend/src/customer_agent/observability/store.py`、`backend/tests/test_observability_api.py`、`frontend/src/App.tsx`、`frontend/src/App.test.tsx`、`docs/project-status.md`。
- 工作区仍包含前序阶段 4、阶段 5 Harness Eval 的未提交改动和未跟踪 `.idea/`、`backend/src/customer_agent/api/memory.py`、`backend/src/customer_agent/eval/`、`backend/src/customer_agent/guardrails/`、`backend/tests/test_eval_harness.py`、`backend/tests/test_memory_api.py`、`backend/tests/test_output_guardrail.py`；本轮未清理或回滚这些既有改动。

下一会话唯一下一步：继续阶段 5，梳理并落地生产化接入预留点。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 5 生产化接入预留点更新（2026-06-26）

阶段 5 的生产化接入预留点已完成：后端新增可测试的生产化 readiness 清单接口，用结构化字段说明未来真实组件的接入位置、当前 MVP 模式、边界和风险，不实际接入外部生产系统。

已完成：

- 新增后端 `customer_agent.production_readiness` 模块，集中维护生产化接入预留清单。
- 新增后端 `GET /api/production-readiness`，返回 `environment` 和 `items`。
- 当前清单覆盖 8 类预留点：`postgresql`、`pgvector`、`redis`、`queue`、`document_parser`、`llm_provider`、`business_adapters`、`observability_exporters`。
- 每个预留点包含 `key`、`status`、`current_mode`、`target`、`boundary`、`risk`。
- `current_mode` 用于说明当前仍是 SQLite/内存/mock/synchronous 等 MVP 模式；`target` 用于说明未来生产组件；`boundary` 用于声明接入必须经过的模块边界；`risk` 用于记录上线前必须处理的风险。

TDD 记录：

- 先新增失败测试：`backend/tests/test_production_readiness_api.py` 要求 `/api/production-readiness` 返回 8 类预留点，并要求每项都有当前模式、目标、边界和风险说明。
- 确认红灯：接口不存在，返回 404。
- 再补最小实现：新增 schema、service、API router，并在 `main.py` 注册路由。

本轮验证：

- 针对性后端测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_production_readiness_api.py`，1 passed。
- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，35 passed；仍有 pytest cache 写入权限 warning，不影响测试通过。
- 本轮未修改前端，未运行 `pnpm test` 或 `pnpm build`。

关键设计决策与原因：

- 生产化预留点做成后端 API，而不是只写文档：这样前端、测试、验收和后续 Dashboard 都能读取同一份结构化清单，避免文档与实现脱节。
- 不接入真实 PostgreSQL、Redis、Celery、LLM 或业务系统：当前 MVP 的目标是预留边界和评估骨架，真实外部系统会引入配置、凭证、网络和不可逆副作用风险。
- `boundary` 字段是安全护栏：例如真实业务 adapter 必须通过 Tool Runtime，并继续执行 approval、idempotency 和 audit；真实 LLM 只能提出动作，不能直接执行工具。
- `status` 只使用 `reserved` 和 `mocked`：避免把预留点误解为生产可用能力。

当前遗留问题、风险和未完成项：

- `/api/production-readiness` 是接入地图，不是生产健康检查；它不能证明外部 PostgreSQL、Redis、LLM 或业务 adapter 已可用。
- 真实生产接入仍需要后续阶段分别实现配置、凭证管理、迁移、连接池、重试、超时、监控和权限控制。
- 当前未把 readiness 清单接入前端展示；本轮只落地后端可验证接口。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增文件：`backend/src/customer_agent/api/production_readiness.py`、`backend/src/customer_agent/production_readiness/__init__.py`、`backend/src/customer_agent/production_readiness/schemas.py`、`backend/src/customer_agent/production_readiness/service.py`、`backend/tests/test_production_readiness_api.py`。
- 本轮修改文件：`backend/src/customer_agent/main.py`、`docs/project-status.md`。
- 工作区仍包含前序阶段 4、阶段 5 Harness Eval、Dashboard Metrics 的未提交改动和未跟踪 `.idea/`、`backend/src/customer_agent/api/memory.py`、`backend/src/customer_agent/eval/`、`backend/src/customer_agent/guardrails/`、`backend/tests/test_eval_harness.py`、`backend/tests/test_memory_api.py`、`backend/tests/test_output_guardrail.py`；本轮未清理或回滚这些既有改动。

下一会话唯一下一步：做阶段 5 总体验收与文档一致性自检。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 5 总体验收与文档一致性自检（2026-06-26）

阶段 5 已完成总体验收：Harness Eval、Dashboard 核心指标展示和生产化接入预留点均已落地，并且与 `docs/plan.md` 的阶段 5 任务和验收条件一致。

验收结果：

- CI 可运行 Harness Eval：`customer_agent.eval.harness.run_eval_suite()` 已接入后端测试，`backend/tests/test_eval_harness.py` 随 `pytest` 执行。
- Dashboard 能展示核心指标：前端 `Dashboard Metrics` 展示 `request_count`、工具成功/阻断率、审批待处理率、转人工率、护栏阻断率、RAG 命中率、延迟和 token 用量；后端 Observability snapshot 提供对应计数和派生指标。
- 关键指标异常能定位到工具、审批或模型输出问题：Observability 记录 trace、audit events、tool metrics、approval metrics、guardrail metrics 和 RAG 命中指标。
- 生产化预留点已落地：`GET /api/production-readiness` 返回 PostgreSQL、pgvector、Redis、队列、文档解析、真实 LLM、真实业务 adapter 和 observability exporters 的接入位置、当前模式、边界和风险。

本轮验证：

- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，35 passed；仍有 pytest cache 写入权限 warning，不影响测试通过。
- 前端完整测试：`pnpm test`，19 passed。
- 前端构建：`pnpm build`，通过。
- 文档自检：`docs/product-spec.md`、`docs/plan.md`、`docs/project-status.md` 和 `docs/decisions.md` 与阶段 5 当前实现一致。

关于“新开会话”提醒的修正：

- 阶段 5 内部的 Harness Eval、Dashboard、生产化预留点和本次自检都属于同一个大阶段的连续子任务。
- 后续只在完整里程碑或大阶段结束时提醒考虑新开会话，不再对阶段内每个子任务重复提醒。

当前遗留问题、风险和未完成项：

- 当前仍未接真实 PostgreSQL、Redis、Celery、LLM、支付、物流或用户账户系统；这些仍是后续生产化阶段任务。
- `latency_ms_p95` 和 `token_usage_total` 当前是预留字段，不代表真实生产指标。
- 当前本地 dev server 未启动，本轮通过自动测试和生产构建完成验收。
- 当前工作区已无未提交 diff；进入下一阶段前不需要再整理本阶段 diff。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 当前 `git status --short --branch` 仅显示 `## codex/spec-ecommerce-agent`，没有已修改、已暂存或未跟踪文件。
- 当前 `git diff --stat` 为空，本阶段实现已经不再停留为工作区 diff。

状态自检：

- 状态一致：阶段 5 已完成总体验收，当前分支为 `codex/spec-ecommerce-agent`。
- 风险一致：未接真实生产系统，延迟和 token 指标仍为预留字段，本地 dev server 未启动。
- git diff 一致：当前工作区干净，没有可整理的未提交 diff。

下一阶段任务：进入生产化阶段规划，优先确定真实组件接入顺序与边界。建议从持久化与运行时可靠性开始：设计 PostgreSQL 替换当前内存/mock 状态的方案，并明确迁移范围、配置边界、审计保留、回滚策略和测试验收标准。

## 阶段 6 规划：持久化与运行时可靠性（2026-06-26）

当前阶段进入生产化规划。第一块任务聚焦持久化与运行时可靠性，不接入真实支付、物流、LLM 或外部生产系统。

规划结果：

- 新增实施计划：`docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`。
- `docs/plan.md` 新增阶段 6，明确持久化与运行时可靠性的任务和验收条件。
- `docs/decisions.md` 新增决策：生产化先做 repository/service 持久化边界，再切真实 PostgreSQL。
- 阶段 6 的首要目标是把审批单、执行幂等键、审计事件和核心指标从进程内状态迁移到可替换持久化边界。
- 第一轮实现建议使用 SQLite-backed repository 验证行为，保持后续 PostgreSQL 切换路径。

关键设计决策与原因：

- 先持久化高风险状态，再替换数据库品牌：审批单、执行幂等键和审计事件直接影响资金动作可控性和证据链可靠性，比是否已经接入真实 PostgreSQL 更关键。
- 先用 SQLite-backed repository：当前本地开发和 CI 不需要外部数据库凭证或服务，同时可以验证 service 重建后的数据保留行为。
- 业务逻辑继续依赖 service/repository 边界：后续切换 PostgreSQL 时应尽量只改配置、迁移和连接层，不重写 Agent 编排、审批和 Tool Runtime。

本轮验证：

- 文档规划变更已写入 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`、`docs/plan.md`、`docs/decisions.md` 和 `docs/project-status.md`。
- 本轮只做规划文档，未修改后端或前端实现代码，因此未运行后端 pytest、前端 test 或 build。

当前遗留问题、风险和未完成项：

- 当前审批单、执行幂等键、审计事件和 metrics 仍依赖进程内状态；服务重启后的可靠性尚未实现。
- 阶段 6 计划还没有执行，PostgreSQL、Alembic、Redis、Celery 和真实外部系统仍未接入。
- 计划中的 SQLAlchemy schema bootstrap 是 MVP 方案；进入真实 PostgreSQL 前仍需要迁移策略、连接池配置、备份/恢复和部署配置。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增文件：`docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`。
- 本轮修改文件：`docs/plan.md`、`docs/decisions.md`、`docs/project-status.md`。
- 工作区还包含上一轮对 `docs/project-status.md` 的状态修正，均属于文档规划变更。

状态自检：

- 状态一致：当前阶段已从阶段 5 收尾推进到阶段 6 生产化规划。
- 风险一致：最主要风险仍是进程内状态尚未持久化，真实生产组件尚未接入。
- 下一步一致：下一步唯一任务是执行持久化计划的第一个任务。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md` 执行 Task 1：Database Session and Schema Bootstrap。

## 阶段 6 Task 1：Database Session and Schema Bootstrap（2026-06-26）

阶段 6 的第一个实现任务已完成：后端新增 SQLAlchemy 数据库边界和 runtime schema bootstrap，为后续审批、执行幂等、审计与指标持久化提供统一基础。

已完成：

- 新增 `backend/src/customer_agent/core/database.py`，集中维护 `create_engine_for_url`、`create_session_factory`、`initialize_database`、`get_session` 和 `check_database`。
- 新增 `backend/src/customer_agent/persistence/models.py`，定义 `approval_requests`、`controlled_execution_keys`、`audit_events` 和 `metric_events` 四张 runtime 表。
- 新增 `backend/src/customer_agent/persistence/__init__.py`，标记持久化 adapter 包。
- 新增 `backend/tests/test_persistence_database.py`，覆盖 schema bootstrap 和 session factory 基础连接行为。
- 更新 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`，将 Task 1 的测试、红灯、实现和绿灯步骤标记为完成；commit 步骤未执行。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_persistence_database.py`，因缺少 `customer_agent.core.database` 失败，符合 TDD 预期。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_persistence_database.py`，2 passed。
- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，37 passed。
- 普通沙箱下 pytest 临时目录创建/清理被 `PermissionError` 阻断；已按权限规则用提升权限完成验证。pytest 仍有 cache 写入 warning，不影响测试通过。

关键设计决策与原因：

- 数据库连接与 session factory 放在 `core.database`：这是后续 SQLite 到 PostgreSQL 切换的单一边界，避免业务模块直接创建 engine。
- runtime 表模型放在 `persistence.models`：表结构和业务决策分离，后续 repository 只负责序列化和读写，不把审批规则塞进 ORM model。
- 当前使用 `Base.metadata.create_all` 做 MVP schema bootstrap：这能快速验证本地持久化边界；进入真实 PostgreSQL 前仍需要 Alembic 迁移策略。
- `controlled_execution_keys.idempotency_key` 使用唯一约束：这是后续跨进程阻断重复受控执行的数据库基础。

当前遗留问题、风险和未完成项：

- 当前只完成表结构和 session bootstrap，审批服务仍使用进程内 dict，执行幂等仍使用进程内 set，Observability 仍使用进程内 Counter/list。
- 还未实现 repository 层，四张表暂未接入业务读写路径。
- `check_database()` 已实现但 `/api/health` 尚未展示数据库状态；这是计划 Task 5。
- 真实 PostgreSQL、Alembic、连接池配置、备份/恢复和部署配置仍未接入。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增实现文件：`backend/src/customer_agent/core/database.py`、`backend/src/customer_agent/persistence/__init__.py`、`backend/src/customer_agent/persistence/models.py`。
- 本轮新增测试文件：`backend/tests/test_persistence_database.py`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`。
- 工作区还包含前一轮阶段 6 规划文档变更：`docs/plan.md`、`docs/decisions.md` 和新增计划文件。

状态自检：

- 状态一致：阶段 6 Task 1 已完成，后端数据库 bootstrap 测试和完整 pytest 均通过。
- 风险一致：当前仍未迁移任何业务状态到持久化表，可靠性风险将在 Task 2 到 Task 4 逐步降低。
- 下一步一致：下一步唯一任务是把 HITL Approval 从进程内 dict 迁移到 repository-backed 持久化存储。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md` 执行 Task 2：Persistent Approval Repository。

## 阶段 6 Task 2：Persistent Approval Repository（2026-06-26）

阶段 6 的第二个实现任务已完成：HITL Approval 已从进程内 dict 迁移到 repository-backed SQLite 持久化边界。审批服务的外部调用方式保持不变，仍然通过 `ApprovalService.create/get/approve/reject` 工作，但底层状态现在写入 `approval_requests` 表。

已完成：

- 新增 `backend/src/customer_agent/persistence/repositories.py`，实现 `ApprovalRepository.save()`、`ApprovalRepository.get()` 和 `ApprovalRepository.clear()`。
- 修改 `backend/src/customer_agent/approval/service.py`，让 `ApprovalService` 依赖 `ApprovalRepository`，不再保存 `_requests` 内存字典。
- 新增 `backend/tests/test_approval_persistence.py`，验证审批单和审批决策在 service 重新实例化后仍可读取。
- 修改 `backend/src/customer_agent/eval/harness.py`，将 Eval 状态重置从访问 `approval_service._requests.clear()` 改为调用 `approval_service.clear()`，避免 Eval 依赖审批服务内部实现。
- 更新 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`，将 Task 2 的测试、红灯、实现和验证步骤标记为完成；commit 步骤未执行。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_approval_persistence.py`，因缺少 `customer_agent.persistence.repositories` 失败，符合 TDD 预期。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_approval_persistence.py`，2 passed。
- 相关回归：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_approval_persistence.py tests/test_approval_memory_contracts.py tests/test_agent_message_api.py`，17 passed。
- Eval 回归：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_eval_harness.py`，1 passed。
- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，39 passed。
- 普通沙箱下 pytest 临时目录创建/清理会触发 `PermissionError`；本轮按权限规则用提升权限完成验证。pytest 仍有 cache 写入 warning，不影响测试通过。

关键设计决策与原因：

- `ApprovalService` 的外部 API 保持不变：调用方和 API 路由不需要知道审批单已经从内存迁到数据库，降低迁移风险。
- `ApprovalRepository` 负责 JSON 序列化 `args_masked` 和 `policy_basis`：这两个字段分别承载受控工具参数证据和政策依据，必须随审批单一起持久化，才能在重启后继续审计和执行。
- `ApprovalRepository.clear()` 只供 Eval/测试重置状态使用：Eval 需要固定、可重复的 case 环境，但不应该再访问 service 的私有字段。
- `initialize_database()` 暂时仍在 `approval.service` 初始化默认服务前调用：这保证现有 API 和 Agent 流程不需要额外启动步骤即可使用 SQLite-backed 审批存储；后续进入真实 PostgreSQL 前应改为应用启动/迁移流程。

如何验证这份改动的效果：

1. 运行 `backend/tests/test_approval_persistence.py`，它会创建审批单、重建 `ApprovalService`，再从同一个 SQLite 文件读回审批单和审批决策。
2. 运行 `backend/tests/test_agent_message_api.py`，确认高金额退款仍会创建 `approval_pending`，说明 Agent 到审批服务的业务链路没有断。
3. 运行 `backend/tests/test_eval_harness.py`，确认 Eval harness 不再依赖旧的 `_requests` 内存字段。

当前遗留问题、风险和未完成项：

- 受控执行幂等键仍使用进程内 set，服务重启后仍可能重复执行已批准动作；这是下一步 Task 3。
- Observability 的 audit events 和 metrics 仍使用进程内 list/Counter；这是后续 Task 4。
- 本轮测试会在默认配置下生成本地 `backend/customer_agent.db`，已在收尾时删除，避免把运行数据提交进仓库。
- 真实 PostgreSQL、Alembic 迁移、连接池和部署配置仍未接入。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增实现文件：`backend/src/customer_agent/persistence/repositories.py`。
- 本轮新增测试文件：`backend/tests/test_approval_persistence.py`。
- 本轮修改实现文件：`backend/src/customer_agent/approval/service.py`、`backend/src/customer_agent/eval/harness.py`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`。
- 工作区还包含前序 Task 1、阶段 6 规划和 `AGENTS.md` 协作规则的未提交改动。

状态自检：

- 状态一致：阶段 6 Task 2 已完成，审批单与审批决策已接入 repository-backed 持久化边界。
- 风险一致：资金动作执行幂等和审计/指标仍未持久化。
- 下一步一致：下一步唯一任务是持久化受控执行幂等键。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md` 执行 Task 3：Persistent Controlled Execution Idempotency。

## 阶段 6 Task 3：Persistent Controlled Execution Idempotency（2026-06-26）

阶段 6 的第三个实现任务已完成：受控工具执行幂等键已从进程内 set 迁移到 repository-backed SQLite 持久化边界。审批通过后的退款执行会先写入 `controlled_execution_keys` 唯一键，重复执行同一个 `tool_name:approval_id` 会被数据库唯一约束阻断。

已完成：

- 新增 `backend/tests/test_execution_idempotency_persistence.py`，验证同一个已批准请求在 `ApprovalExecutionService` 重新实例化后仍会被识别为重复执行。
- 修改 `backend/src/customer_agent/persistence/repositories.py`，新增 `ExecutionRepository.reserve_idempotency_key()` 和 `ExecutionRepository.clear()`。
- 修改 `backend/src/customer_agent/approval/execution.py`，让 `ApprovalExecutionService` 依赖 `ExecutionRepository`，不再使用 `_executed_idempotency_keys` 进程内 set。
- 修改 `backend/src/customer_agent/eval/harness.py`，将 Eval 状态重置从访问 `approval_execution_service._executed_idempotency_keys.clear()` 改为调用 `approval_execution_service.clear()`。
- 更新 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`，将 Task 3 的测试、红灯、实现和验证步骤标记为完成；commit 步骤未执行。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_execution_idempotency_persistence.py`，因缺少 `ExecutionRepository` 失败，符合 TDD 预期。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_execution_idempotency_persistence.py tests/test_tool_runtime_execution.py`，3 passed。
- 相关回归：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_eval_harness.py tests/test_tool_runtime_execution.py tests/test_approval_persistence.py`，5 passed。
- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，40 passed。
- 普通沙箱下 pytest 临时目录创建/清理会触发 `PermissionError`；本轮按权限规则用提升权限完成验证。pytest 仍有 cache 写入 warning，不影响测试通过。

关键设计决策与原因：

- 幂等键先写数据库再执行工具：如果同一个审批动作已经被保留过幂等键，第二次请求会直接返回 `idempotency_key_reused`，避免服务重启后重复执行资金动作。
- `controlled_execution_keys.idempotency_key` 使用数据库唯一约束作为硬边界：比进程内 set 更可靠，也为未来多进程/多实例部署打基础。
- `ApprovalExecutionService` 外部 API 保持不变：API 路由仍调用 `execute(approval)`，迁移只发生在执行服务内部，降低对上层业务流的影响。
- `ExecutionRepository.clear()` 只用于 Eval/测试重置：Eval 需要确定性环境，但不应该直接依赖执行服务内部字段。

如何验证这份改动的效果：

1. 运行 `backend/tests/test_execution_idempotency_persistence.py`，它会第一次执行成功，重建 `ApprovalExecutionService` 后再次执行同一审批，断言第二次被 `idempotency_key_reused` 阻断。
2. 运行 `backend/tests/test_tool_runtime_execution.py`，确认审批通过后受控工具仍能正常执行，审批未通过仍会被阻断。
3. 运行 `backend/tests/test_eval_harness.py`，确认 Eval harness 不再依赖旧的 `_executed_idempotency_keys` 内存字段。

当前遗留问题、风险和未完成项：

- Observability 的 audit events 和 metrics 仍使用进程内 list/Counter；这是下一步 Task 4。
- 当前幂等键是在工具执行前保留；如果未来真实工具执行出现“预留成功但执行失败”的恢复语义，需要增加 execution attempt/status 表达。
- 本轮测试会在默认配置下生成本地 `backend/customer_agent.db`，已在收尾时删除，避免把运行数据提交进仓库。
- 真实 PostgreSQL、Alembic 迁移、连接池和部署配置仍未接入。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增测试文件：`backend/tests/test_execution_idempotency_persistence.py`。
- 本轮修改实现文件：`backend/src/customer_agent/persistence/repositories.py`、`backend/src/customer_agent/approval/execution.py`、`backend/src/customer_agent/eval/harness.py`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`。
- 工作区还包含前序 Task 1、Task 2、阶段 6 规划和 `AGENTS.md` 协作规则的未提交改动。

状态自检：

- 状态一致：阶段 6 Task 3 已完成，受控执行幂等键已接入 repository-backed 持久化边界。
- 风险一致：审计事件和指标仍未持久化，真实生产数据库迁移仍未接入。
- 下一步一致：下一步唯一任务是持久化 Audit Event 和 Metrics Event。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md` 执行 Task 4：Persistent Audit and Metrics Events。

## 阶段 6 Task 4：Persistent Audit and Metrics Events（2026-06-26）

阶段 6 的第四个实现任务已完成：Observability 的关键 Audit Event 和 Metrics Event 已接入 SQLite-backed repository 持久化边界。`ObservabilityStore` 仍保留 trace id 和 trace steps 的进程内展示行为，但审计事件和核心指标现在会同步写入 `audit_events` 与 `metric_events` 表；当 store 重新实例化后，可以从同一个 SQLite 文件读回审计事件和指标计数。

已完成：

- 新增 `backend/tests/test_observability_persistence.py`，验证 audit event 和 metric increment 在 `ObservabilityStore` 重建后仍可读取。
- 修改 `backend/src/customer_agent/persistence/repositories.py`，新增 `ObservabilityRepository.append_audit_event()`、`list_audit_events()`、`increment_metric()`、`get_metrics()` 和 `clear()`。
- 修改 `backend/src/customer_agent/observability/store.py`，新增 `record_audit_event()`、`increment_metric()` 和 `clear()`，并让 Agent 响应、审批决策、受控执行记录统一通过这些方法写入内存视图和 SQLite repository。
- 修改 `backend/src/customer_agent/eval/harness.py`，将 Eval 的 Observability 状态重置改为调用 `observability_store.clear()`，避免继续访问 `_audit_events`、`_metrics` 等私有字段。
- 更新 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`，将 Task 4 的测试、红灯、实现和验证步骤标记为完成；commit 步骤未执行。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_observability_persistence.py`，因缺少 `ObservabilityRepository` 导入失败，符合 TDD 预期。
- 目标测试与回归：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_observability_persistence.py tests/test_observability_api.py`，5 passed。
- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，42 passed。
- 普通沙箱下 pytest 临时目录创建/清理会触发 `PermissionError`；本轮按权限规则用提升权限完成验证。pytest 仍有 cache 写入 warning，不影响测试通过。

关键设计决策与原因：

- Audit Event 使用 append-only 表：审计事件承载审批、执行、护栏和 Agent 响应的证据链，写入 `audit_events` 后，store 重建仍能保留关键证据。
- Metrics 使用 `conversation_id + metric_name + source_key` 唯一约束聚合：当前 SQLite MVP 先支持核心计数累加，Dashboard 仍通过 `ObservabilityStore.snapshot()` 统一生成派生 rate 字段。
- 当前进程已有内存视图时，snapshot 优先返回当前进程数据；store 重建后再从 SQLite 回读。这样既保留现有 API 测试对单次请求视图的预期，也证明持久化边界能跨 store 实例读取。
- Trace steps 暂未持久化：本次 Task 4 只覆盖计划要求的 Audit Event 和 Metrics Event；trace steps 仍是进程内展示数据，后续如要形成完整分布式 tracing，应接入 OpenTelemetry/exporter。

当前已实现的 SQLite 持久化边界：

- `approval_requests`：HITL Approval 审批单、审批状态、审批人、审批意见、政策依据和受控工具参数证据。
- `controlled_execution_keys`：审批通过后的受控执行幂等键，用数据库唯一约束阻断同一 `tool_name:approval_id` 重复执行。
- `audit_events`：关键审计事件，包括 Agent 响应、审批决策、护栏事件和受控执行结果。
- `metric_events`：核心指标计数，包括请求数、intent 分布、工具成功/阻断、审批、护栏、RAG 和执行计数；Dashboard 派生 rate 仍由后端 snapshot 统一计算。

未来迁移 PostgreSQL 的前置条件和待办：

- 引入 Alembic 迁移脚本，把当前 `Base.metadata.create_all` 的 MVP schema bootstrap 升级为可审计、可回滚的 migration 流程。
- 配置生产 `CUSTOMER_AGENT_DATABASE_URL`、连接池参数、超时、重试策略和部署环境密钥管理。
- 设计 PostgreSQL 备份/恢复、数据保留周期、审计事件归档和最小权限账号。
- 明确多进程/多实例并发语义，特别是 metrics 聚合、幂等键预留成功但真实工具执行失败时的恢复状态。
- 在接入真实生产数据库前补充迁移演练、回滚演练和生产健康检查；这些都不是当前 Task 4 范围，本轮未接入 PostgreSQL、Alembic、连接池或备份恢复。

如何验证这份改动的效果：

1. 运行 `backend/tests/test_observability_persistence.py`，它会写入 audit event 和 metric，重建 `ObservabilityStore` 后从同一个 SQLite 文件读回数据。
2. 运行 `backend/tests/test_observability_api.py`，确认现有 Observability API 的 trace、audit trail、metrics 和 Dashboard 派生指标仍保持原行为。
3. 运行后端完整 `pytest`，确认 Approval、Execution、Eval、Guardrails、Memory、RAG 和 Observability 回归都通过。

当前遗留问题、风险和未完成项：

- `/api/health` 尚未返回数据库状态；这是下一步 Task 5。
- Trace steps 仍未持久化，当前只保留进程内展示；未来如要完整生产 tracing，应接入 OpenTelemetry 或等价 exporter。
- SQLite-backed repository 是本地 MVP 持久化边界，不等同于生产 PostgreSQL 能力；真实生产数据库迁移仍需 Alembic、连接池、备份恢复、权限和部署配置。
- 本轮测试会在默认配置下生成本地 `backend/customer_agent.db`，已在收尾时删除，避免把运行数据提交进仓库。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增测试文件：`backend/tests/test_observability_persistence.py`。
- 本轮修改实现文件：`backend/src/customer_agent/persistence/repositories.py`、`backend/src/customer_agent/observability/store.py`、`backend/src/customer_agent/eval/harness.py`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`。
- 工作区还包含前序 Task 1、Task 2、Task 3、阶段 6 规划和 `AGENTS.md` 协作规则的未提交改动。

状态自检：

- 状态一致：阶段 6 Task 4 已完成，Audit Event 和 Metrics Event 已接入 SQLite-backed repository 持久化边界。
- 风险一致：真实 PostgreSQL、Alembic、连接池、备份恢复和 trace 持久化仍未接入，均属于后续生产化阶段。
- 下一步一致：下一步唯一任务是让 `/api/health` 区分 API 存活和数据库可用性。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md` 执行 Task 5：Database-Aware Health Check。

## 阶段 6 Task 5：Database-Aware Health Check（2026-06-26）

阶段 6 的第五个实现任务已完成：`/api/health` 现在不仅返回 API 服务存活状态，也会返回数据库可用性状态。当前仍使用 SQLite-backed database boundary，不接入 PostgreSQL、Alembic、连接池或备份恢复。

已完成：

- 修改 `backend/tests/test_health.py`，要求 `/api/health` 响应包含 `database.status`。
- 修改 `backend/src/customer_agent/api/health.py`，调用 `check_database()` 执行数据库连通性检查。
- `/api/health` 在数据库可用时返回 `status: "ok"` 和 `database.status: "ok"`；数据库不可用时返回 `status: "degraded"` 和 `database.status: "unavailable"`。
- 更新 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`，将 Task 5 的测试、红灯、实现和验证步骤标记为完成；commit 步骤未执行。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_health.py`，因响应缺少 `database` 字段失败，符合 TDD 预期。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_health.py`，1 passed。
- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，42 passed。
- 清理后复验：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_health.py`，1 passed。
- 普通沙箱下 pytest 临时目录创建/清理会触发 `PermissionError`；本轮按权限规则用提升权限完成验证。pytest 仍有 cache 写入 warning，不影响测试通过。

关键设计决策与原因：

- Health response 区分服务状态和数据库状态：API 进程能响应不代表持久化层可用，`database.status` 让调用方和后续运维检查能明确区分这两类问题。
- 数据库不可用时使用 `degraded` 而不是直接返回进程失败：当前 `/api/health` 仍能说明服务进程存活，但需要暴露持久化层异常，避免误判为全系统健康。
- `check_database()` 仍位于 `core.database`：数据库连通性检查复用统一数据库边界，避免 health API 自己创建 engine 或绕过配置。

如何验证这份改动的效果：

1. 运行 `backend/tests/test_health.py`，确认 `/api/health` 返回 `database.status: "ok"`。
2. 运行后端完整 `pytest`，确认加入数据库健康字段后没有破坏其他 API、Approval、Execution、Observability 和 Eval 行为。

当前遗留问题、风险和未完成项：

- 当前 health check 只验证 SQLite 连接可执行 `SELECT 1`；不代表真实 PostgreSQL 连接池、迁移状态、备份恢复或多实例写入能力。
- PostgreSQL、Alembic、连接池、备份恢复、最小权限账号和部署密钥管理仍是后续生产化阶段待办，未混入当前 Task 5。
- 本轮测试会在默认配置下生成本地 `backend/customer_agent.db`，已在收尾时删除，避免把运行数据提交进仓库。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮修改实现文件：`backend/src/customer_agent/api/health.py`。
- 本轮修改测试文件：`backend/tests/test_health.py`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`。
- 工作区还包含前序 Task 1、Task 2、Task 3、Task 4、阶段 6 规划和 `AGENTS.md` 协作规则的未提交改动。

状态自检：

- 状态一致：阶段 6 Task 5 已完成，`/api/health` 已能区分 API 存活和数据库可用性。
- 风险一致：真实 PostgreSQL、Alembic、连接池和备份恢复仍未接入，均属于后续生产化阶段。
- 下一步一致：下一步唯一任务是执行阶段 6 文档与状态收尾。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md` 执行 Task 6：Documentation and Stage Status。

## 阶段 6 Task 6：Documentation and Stage Status（2026-06-26）

阶段 6 的第六个任务已完成：文档与阶段状态已同步，SQLite-backed 持久化与运行时可靠性切片完成收尾。本轮只做文档状态核对和阶段总结，不新增后端或前端功能。

当前完成的里程碑与已验收功能：

- 阶段 6 第一块生产化切片已完成，范围限定为 SQLite-backed 持久化与运行时可靠性。
- 数据库边界已建立：`core.database` 提供 engine、session factory、schema bootstrap 和 `check_database()`。
- 审批单已持久化：HITL Approval 从进程内 dict 迁移到 `approval_requests`。
- 受控执行幂等键已持久化：重复执行同一 `tool_name:approval_id` 会被 `controlled_execution_keys` 唯一约束阻断。
- Observability 关键审计与指标已持久化：Audit Event 写入 `audit_events`，核心 Metrics 写入 `metric_events`。
- `/api/health` 已返回数据库状态：API 存活和数据库可用性可以区分。

修改过的核心文件及职责：

- `backend/src/customer_agent/core/database.py`：统一数据库连接、session factory、schema bootstrap 和健康检查边界。
- `backend/src/customer_agent/persistence/models.py`：定义 SQLite-backed runtime 表结构，包含审批、执行幂等、审计事件和指标事件。
- `backend/src/customer_agent/persistence/repositories.py`：封装 `ApprovalRepository`、`ExecutionRepository` 和 `ObservabilityRepository` 的持久化读写逻辑。
- `backend/src/customer_agent/approval/service.py`：保持审批服务外部 API 不变，底层改为 repository-backed 存储。
- `backend/src/customer_agent/approval/execution.py`：保持受控执行服务外部 API 不变，底层改为数据库唯一约束幂等。
- `backend/src/customer_agent/observability/store.py`：保留 trace 展示内存视图，同时把 audit events 和 metrics 写入持久化 repository。
- `backend/src/customer_agent/api/health.py`：返回服务状态和数据库状态。
- `backend/src/customer_agent/eval/harness.py`：通过公开 `clear()` 方法重置审批、执行和 observability 状态，避免访问私有字段。
- `backend/tests/test_persistence_database.py`、`backend/tests/test_approval_persistence.py`、`backend/tests/test_execution_idempotency_persistence.py`、`backend/tests/test_observability_persistence.py`、`backend/tests/test_health.py`：覆盖本阶段持久化与健康检查行为。
- `docs/plan.md`、`docs/decisions.md`、`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-persistence-runtime-reliability.md`：记录阶段 6 范围、决策、执行状态和后续边界。

已执行的测试、构建命令及结果：

- Task 1：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_persistence_database.py`，2 passed。
- Task 2：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_approval_persistence.py tests/test_approval_memory_contracts.py tests/test_agent_message_api.py`，17 passed；`tests/test_eval_harness.py`，1 passed；完整后端 pytest，39 passed。
- Task 3：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_execution_idempotency_persistence.py tests/test_tool_runtime_execution.py`，3 passed；相关回归 5 passed；完整后端 pytest，40 passed。
- Task 4：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_observability_persistence.py tests/test_observability_api.py`，5 passed；完整后端 pytest，42 passed。
- Task 5：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_health.py`，1 passed；完整后端 pytest，42 passed。
- pytest 在当前 Windows 沙箱下仍有 `.pytest_cache` 写入权限 warning，不影响测试通过。

关键设计决策与原因：

- 先做 SQLite-backed repository，再切真实 PostgreSQL：当前最大风险是审批、幂等、审计和指标随进程重启丢失；先稳定 repository/service 边界，后续可切换数据库实现。
- 业务服务外部 API 保持不变：审批、执行、observability 和 health 的调用方不需要知道底层从内存迁移到 SQLite，降低迁移风险。
- `Base.metadata.create_all` 仅用于本地 MVP schema bootstrap：它适合当前学习型本地环境，但不替代真实生产迁移流程。
- `/api/health` 使用 `degraded` 表示数据库不可用：API 进程存活和持久化层可用性是两类不同状态，需要分开暴露。

当前遗留问题、风险和未完成项：

- 真实 PostgreSQL 尚未接入；当前只是 SQLite-backed 持久化边界验证。
- Alembic migration、连接池配置、备份恢复、最小权限账号、部署密钥管理仍是后续生产化阶段待办。
- Trace steps 仍为进程内展示数据；完整生产 tracing 后续应接入 OpenTelemetry 或等价 exporter。
- 当前 metrics 聚合是 MVP 计数实现；真实多实例环境下需要进一步定义并发写入、聚合窗口和导出策略。
- 工作区包含阶段 6 多个任务的未提交改动，下一步应先整理 diff 和提交策略，不要继续顺手新增功能。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 工作区包含阶段 6 规划、Task 1 到 Task 6 的未提交改动，以及 `AGENTS.md` 协作规则改动。
- 已确认测试运行生成的 `backend/customer_agent.db` 已删除，不应进入提交。

状态自检：

- 状态一致：阶段 6 SQLite-backed 持久化与运行时可靠性切片已完成，`docs/plan.md`、`docs/decisions.md` 和本状态文档均记录了阶段边界。
- 风险一致：真实 PostgreSQL、Alembic、连接池、备份恢复和生产 tracing 仍未接入，明确留给后续生产化阶段。
- 下一步一致：下一步唯一任务是整理当前 git diff，决定提交策略并准备阶段 6 收尾提交。

下一步唯一任务：整理当前 git diff，决定提交策略并准备阶段 6 收尾提交。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 6 Diff 整理与提交策略（2026-06-26）

本轮只整理当前 git diff 和提交策略，不新增后端或前端功能代码。结论是：阶段 6 SQLite-backed 持久化与运行时可靠性改动已经形成一个完整的 staged 变更集，适合按一个阶段 6 收尾提交处理；`AGENTS.md` 协作规则改动当前仍是 unstaged，应单独确认是否纳入另一个文档/流程提交，不建议混入阶段 6 runtime 提交。

已完成：

- 核对 `git status --short --branch`：当前分支为 `codex/spec-ecommerce-agent`。
- 核对 unstaged diff：当前未暂存 diff 只有 `AGENTS.md`，内容是协作规则新增“每次改动后说明改了什么、作用和验证方式”，以及补齐文件末尾换行。
- 核对 staged diff：阶段 6 相关实现、测试和文档均已 staged，包含 18 个文件，统计为 2120 insertions、54 deletions。
- 确认 staged 变更范围：数据库边界、审批持久化、受控执行幂等持久化、Observability 审计/指标持久化、健康检查数据库状态、阶段 6 计划与状态文档。

提交策略：

- 建议提交 1：阶段 6 runtime 收尾提交，只包含当前 staged 的 18 个文件。
- 建议提交信息：`Implement SQLite-backed runtime persistence`。
- `AGENTS.md` 不放入该提交：它是协作流程规则，不是阶段 6 runtime 行为；若需要保留，应单独作为文档/协作规则提交。
- 当前不继续新增功能：真实 PostgreSQL、Alembic、连接池、备份恢复、生产 tracing 和多实例 metrics 聚合留给后续生产化阶段。

本轮验证：

- 已执行 diff 核对命令：`git diff --cached --name-status`、`git diff --cached --stat`、`git diff -- AGENTS.md`。
- 后端完整测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`。普通沙箱先因 Windows Temp 目录 `.lock` 创建权限失败，重跑提升权限后通过：42 passed，1 个 pytest cache 写入 warning。
- 测试生成的未跟踪运行数据 `backend/customer_agent.db` 已清理，避免把本地 SQLite 数据提交进仓库。
- 本轮没有修改前端代码，因此未重新运行 `pnpm test` 或 `pnpm build`。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- staged：阶段 6 runtime、测试和文档收尾变更。
- unstaged：`AGENTS.md` 协作规则变更，以及本轮追加到 `docs/project-status.md` 的 diff 整理与验证记录；后者应纳入阶段 6 收尾提交。
- 当前未发现未跟踪文件；测试临时生成的 `backend/customer_agent.db` 已删除。

状态自检：

- 状态一致：阶段 6 SQLite-backed 持久化与运行时可靠性切片仍是已完成状态。
- 风险一致：真实生产数据库和生产 tracing 仍未接入，未混入本次提交策略。
- git diff 一致：阶段 6 runtime 变更和 `AGENTS.md` 协作规则变更已明确分离；本状态小节用于记录提交策略，应随阶段 6 staged 变更一起提交。

下一步唯一任务：将本轮 `docs/project-status.md` 状态记录暂存到阶段 6 收尾提交中，然后提交 staged 的阶段 6 runtime 变更；`AGENTS.md` 是否单独提交需另行确认。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 7 规划：PostgreSQL Migration Readiness（2026-06-26）

阶段 6 收尾提交已完成，当前工作区曾经的阶段 6 runtime 变更已落盘为两个独立提交：

- `a98ee76 Implement SQLite-backed runtime persistence`
- `4521d55 Clarify change reporting workflow`

本轮继续推进的下一步是规划阶段 7，不新增后端或前端运行时代码。阶段 7 聚焦 PostgreSQL 迁移准备与 schema 版本化，第一步不是接入真实 PostgreSQL，而是先建立 Alembic migration 边界。

已完成：

- 新增实施计划：`docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`。
- 更新 `docs/plan.md`，新增阶段 7：PostgreSQL 迁移准备与 Schema 版本化。
- 更新本状态文档顶部的当前阶段和下一步，避免继续指向已经完成的阶段 6 提交任务。

关键设计决策与原因：

- 先做 Alembic migration 边界，再接真实 PostgreSQL：审批、执行幂等、审计和指标表已经成为可审计证据链，生产 schema 需要版本化、可审查、可回滚，不能依赖应用导入时隐式 `create_all`。
- 阶段 7 Task 1 只引入 Alembic 配置与迁移环境：它为后续初始 migration、启动边界调整和 PostgreSQL 连接策略打基础，不混入真实支付、物流、LLM 或外部生产系统。
- `docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md` 使用任务拆分方式记录每一步测试、实现和提交边界，便于后续按任务执行和复核。

本轮验证：

- 已核对 `git status --short --branch`：阶段 6 两个提交后工作区干净。
- 已核对 `git log --oneline -5`：最近两个提交分别为阶段 6 runtime 和 `AGENTS.md` 协作规则。
- 本轮只新增/修改规划文档，未修改后端或前端运行时代码，因此未重新运行后端 pytest、前端 test 或 build。

当前遗留问题、风险和未完成项：

- Alembic 还未接入，当前生产 schema 版本化仍未实现。
- 真实 PostgreSQL、PostgreSQL 驱动、连接池、部署环境变量、备份恢复和迁移演练仍未接入。
- 阶段 7 计划中的代码片段需要在执行任务时按现有 `main.py` 和测试结构再次核对，不能跳过 TDD 验证。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增文件：`docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`。
- 本轮修改文件：`docs/plan.md`、`docs/project-status.md`。
- 阶段 6 runtime 和 `AGENTS.md` 协作规则已分别提交，当前新 diff 只包含阶段 7 规划与状态同步。

状态自检：

- 状态一致：阶段 6 已提交完成，阶段 7 已进入规划阶段。
- 风险一致：真实 PostgreSQL 和 migration 仍未实现，当前只完成计划与里程碑更新。
- 下一步一致：唯一下一步是执行阶段 7 Task 1：Alembic Dependency and Configuration。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md` 执行 Task 1：Alembic Dependency and Configuration。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## 阶段 7 Task 1：Alembic Dependency and Configuration（2026-06-26）

阶段 7 的第一个实现任务已完成：后端已具备 Alembic migration 配置入口，并把迁移环境连接到现有 `customer_agent.persistence.models.Base.metadata`。本轮不创建具体 schema migration，也不接入真实 PostgreSQL。

已完成：

- 新增 `backend/tests/test_migrations.py`，验证迁移配置入口文件存在。
- 修改 `backend/pyproject.toml`，新增 `alembic>=1.14,<2.0` 依赖声明。
- 新增 `backend/alembic.ini`，定义 Alembic script location、Python path 和日志配置。
- 新增 `backend/migrations/env.py`，从 `CUSTOMER_AGENT_DATABASE_URL` 读取数据库 URL，并把 Alembic `target_metadata` 绑定到当前持久化模型 `Base.metadata`。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`，将 Task 1 步骤标记为完成。

关键设计决策与原因：

- Alembic 环境复用 `get_settings().database_url`：后续本地 SQLite、CI SQLite 和未来 PostgreSQL 都通过同一个配置入口切换，避免迁移命令和应用运行时使用不同数据库 URL。
- `target_metadata` 直接使用 `persistence.models.Base.metadata`：这样后续生成或审查 migration 时能以当前 runtime persistence schema 为准，减少模型和 migration 漂移。
- 本轮只做配置脚手架，不创建初始 migration：Task 1 的目标是先建立迁移命令边界；实际表结构固化留给 Task 2，便于单独测试 `alembic upgrade head`。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_migrations.py`，因缺少 `backend/alembic.ini` 失败，符合 TDD 预期。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_migrations.py`，1 passed，1 个 pytest cache 写入 warning。
- 本地依赖检查：`.venv\Scripts\python.exe -c "import alembic; print(alembic.__version__)"`，输出 `1.18.5`。
- 后端完整测试：普通沙箱先因 Windows Temp 目录 `.lock` 创建权限失败；安装 Alembic 后提升权限重跑 `$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest` 通过，43 passed，1 个 pytest cache 写入 warning。
- 测试生成的未跟踪运行数据 `backend/customer_agent.db` 已清理，避免把本地 SQLite 数据提交进仓库。

如何验证这份改动的效果：

1. 查看 `backend/alembic.ini`，确认 `script_location = migrations` 且 `prepend_sys_path = src`。
2. 查看 `backend/migrations/env.py`，确认 `target_metadata = Base.metadata` 且数据库 URL 来自 `get_settings().database_url`。
3. 运行 `backend/tests/test_migrations.py`，确认迁移配置入口存在。

当前遗留问题、风险和未完成项：

- 当前仅建立 Alembic 配置脚手架，尚未创建实际 migration；本地 `.venv` 已安装 Alembic 1.18.5，仓库层面通过 `backend/pyproject.toml` 声明依赖。
- 初始 runtime persistence migration 尚未创建；`alembic upgrade head` 的 schema 验证是下一步 Task 2。
- 真实 PostgreSQL、驱动、连接池、部署环境变量和迁移演练仍未接入。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增文件：`backend/alembic.ini`、`backend/migrations/env.py`、`backend/tests/test_migrations.py`。
- 本轮修改文件：`backend/pyproject.toml`、`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`。

状态自检：

- 状态一致：阶段 7 Task 1 已完成，Alembic 配置入口已经存在。
- 风险一致：初始 migration 和真实 PostgreSQL 均未实现，明确留给后续任务。
- 下一步一致：唯一下一步是执行 Task 2：Initial Runtime Persistence Migration。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md` 执行 Task 2：Initial Runtime Persistence Migration。

## 阶段 7 Task 2：Initial Runtime Persistence Migration（2026-06-26）

阶段 7 的第二个实现任务已完成：当前 runtime persistence schema 已固化为第一条 Alembic migration，`alembic upgrade head` 可以在本地 SQLite 测试库中创建审批、执行幂等、审计事件和指标事件表。

已完成：

- 修改 `backend/tests/test_migrations.py`，新增 `test_alembic_upgrade_creates_runtime_tables()`，通过真实 `python -m alembic upgrade head` 验证 migration 建表结果。
- 新增 `backend/migrations/versions/20260626_0001_runtime_persistence.py`，创建 `approval_requests`、`controlled_execution_keys`、`audit_events` 和 `metric_events` 四张 runtime persistence 表。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`，将 Task 2 步骤标记为完成。

关键设计决策与原因：

- 初始 migration 显式创建四张表和关键索引：审批、幂等、审计和指标都属于高风险动作证据链，schema 必须能被审查和回滚，不能只靠 `Base.metadata.create_all` 隐式建表。
- `controlled_execution_keys.idempotency_key` 使用唯一索引：它是阻断重复受控执行的数据库硬边界，后续迁移 PostgreSQL 时也必须保留。
- migration 测试使用 workspace 内自清理 SQLite 文件：避免 pytest `tmp_path` 在当前 Windows 沙箱中触发临时目录权限问题，同时仍通过真实 Alembic 命令验证建表行为。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_migrations.py`，失败原因为 `alembic upgrade head` 后只有 `alembic_version`，缺少四张 runtime 表，符合 TDD 预期。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_migrations.py`，2 passed，1 个 pytest cache 写入 warning。
- 后端完整测试尝试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest` 运行到 37 passed，但 7 个使用 `tmp_path` 的测试在 setup 阶段因当前沙箱无法扫描临时目录而报 `PermissionError`；本轮无法使用提升权限复验完整套件。

如何验证这份改动的效果：

1. 运行 `backend/tests/test_migrations.py`，确认 `alembic upgrade head` 会创建四张 runtime 表。
2. 查看 `backend/migrations/versions/20260626_0001_runtime_persistence.py`，确认 `upgrade()` 和 `downgrade()` 都包含四张表。
3. 如环境允许提升权限或具备正常 Temp 权限，运行后端完整 `pytest` 做全量回归。

当前遗留问题、风险和未完成项：

- 完整后端 pytest 本轮受沙箱 Temp 权限限制未能跑完；已确认失败点在 pytest `tmp_path` setup，而不是业务断言。
- Task 3 仍需调整启动边界，避免业务模块 import 时隐式调用 `initialize_database()`。
- 真实 PostgreSQL、驱动、连接池、部署环境变量和迁移演练仍未接入。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增文件：`backend/migrations/versions/20260626_0001_runtime_persistence.py`。
- 本轮修改文件：`backend/tests/test_migrations.py`、`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`。

状态自检：

- 状态一致：阶段 7 Task 2 已完成，初始 runtime persistence migration 已创建。
- 风险一致：完整后端 pytest 受环境权限限制，真实 PostgreSQL 仍未接入。
- 下一步一致：唯一下一步是执行 Task 3：Startup Boundary and Health Regression。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md` 执行 Task 3：Startup Boundary and Health Regression。

## 阶段 7 Task 3：Startup Boundary and Health Regression（2026-06-26）

阶段 7 的第三个实现任务已完成：数据库 schema bootstrap 不再由审批服务或观测存储模块在 import 时隐式触发，而是收口到 FastAPI `create_app()` 启动路径。当前只在 SQLite URL 下调用本地 `create_all()`，为后续 PostgreSQL 环境保留 Alembic 作为生产 schema 边界。

已完成内容：

- 修改 `backend/src/customer_agent/core/database.py`，新增 `initialize_local_database_if_needed()`。它的作用是把 SQLite 本地/测试 bootstrap 和未来 PostgreSQL migration 边界区分开：SQLite 仍可自动建表，非 SQLite 不会绕过 Alembic 隐式建表。
- 修改 `backend/src/customer_agent/main.py`，在 `create_app()` 中调用 `initialize_local_database_if_needed()`。这让应用启动成为唯一的本地 schema bootstrap 入口，避免业务服务模块导入时产生数据库副作用。
- 修改 `backend/src/customer_agent/approval/service.py` 和 `backend/src/customer_agent/observability/store.py`，移除 import-time `initialize_database()` 调用。审批、审计和指标服务现在只负责业务读写，不负责 schema 创建。
- 修改 `backend/tests/test_health.py`，将 `request_health()` 提升到模块作用域，新增健康接口 database shape 回归测试，并新增 `create_app()` 调用本地数据库初始化的边界测试。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`，将 Task 3 步骤标记为完成。

关键设计决策与原因：

- `initialize_database()` 继续保留：它仍是测试和本地 SQLite bootstrap 的底层能力，避免为了迁移边界一次性重写现有测试与 MVP 启动方式。
- `initialize_local_database_if_needed()` 增加 SQLite 判断：这是为了明确 `create_all()` 只服务本地 SQLite fallback；未来 `CUSTOMER_AGENT_DATABASE_URL` 指向 PostgreSQL 时，schema 应由 Alembic migration 管理。
- 移除服务模块 import 副作用：审批和 Observability 都承载资金动作证据链，模块导入不应悄悄改变数据库结构，否则生产部署、迁移审计和故障定位都会变得不透明。
- 健康接口只保留 `database.status`：当前 health contract 只声明数据库可用性，不暴露迁移版本、连接池细节或内部 schema 信息，避免提前承诺尚未完成的生产能力。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_health.py`，新增启动边界测试先失败，原因是 `customer_agent.main` 尚无 `initialize_local_database_if_needed`。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_health.py`，3 passed，1 个 pytest cache 写入 warning。
- 迁移回归：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_migrations.py`，2 passed，1 个 pytest cache 写入 warning。
- 完整后端 pytest 尝试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，39 passed；7 个依赖 pytest `tmp_path` 的测试在 setup 阶段因当前 Windows 沙箱 `%TEMP%` 下 `.lock` 创建权限报 `PermissionError`，不是业务断言失败。

如何验证这份改动的效果：

1. 运行 `backend/tests/test_health.py`，确认 `create_app()` 会调用本地数据库初始化函数，且 `/api/health` 的 `database` 字段只暴露 `status`。
2. 查看 `backend/src/customer_agent/approval/service.py` 和 `backend/src/customer_agent/observability/store.py`，确认文件末尾不再调用 `initialize_database()`。
3. 查看 `backend/src/customer_agent/core/database.py`，确认 `initialize_local_database_if_needed()` 只在 `database_url` 以 `sqlite` 开头时执行 `initialize_database()`。

当前遗留问题、风险和未完成项：

- 完整后端 pytest 本轮仍受当前 Windows 沙箱 Temp 权限限制，依赖 `tmp_path` 的 7 个测试无法完成 setup；目标测试和迁移测试已通过。
- 真实 PostgreSQL、驱动、连接池、部署环境变量和迁移演练仍未接入。
- Alembic migration 已存在，但应用启动尚未执行生产迁移检查或失败快停；这应在后续任务中结合真实 PostgreSQL 策略处理。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮修改实现文件：`backend/src/customer_agent/core/database.py`、`backend/src/customer_agent/main.py`、`backend/src/customer_agent/approval/service.py`、`backend/src/customer_agent/observability/store.py`。
- 本轮修改测试文件：`backend/tests/test_health.py`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`。

状态自检：

- 状态一致：阶段 7 Task 3 已完成，启动边界已从服务模块 import 副作用收口到 app factory。
- 风险一致：完整 pytest 受环境权限限制，真实 PostgreSQL 与生产迁移检查仍未接入。
- 下一步一致：唯一下一步是执行 Task 4：Documentation and Status Closeout。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md` 执行 Task 4：Documentation and Status Closeout。

## 阶段 7 Task 4：Documentation and Status Closeout（2026-06-26）

阶段 7 的文档与状态收尾已完成：PostgreSQL 迁移准备的核心边界已经写入项目决策和状态文档。当前完成的是 schema 版本化准备，不是接入真实 PostgreSQL。

已完成内容：

- 修改 `docs/decisions.md`，新增第 11 条决策：Alembic migrations 是生产 schema 的事实来源。
- 修改 `docs/project-status.md`，更新顶部当前阶段和下一步，并新增本 Task 4 收尾记录。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`，将 Task 4 步骤标记为完成。

关键设计决策与原因：

- `Base.metadata.create_all` 只保留给本地 SQLite MVP bootstrap 和测试辅助：它方便本地启动和快速测试，但不提供生产 schema 审查、版本化或回滚能力。
- PostgreSQL 或任何长期运行环境必须通过 Alembic migration 管理 schema：审批单、执行幂等键、审计事件和指标事件是可审计证据链，schema 变化必须能被代码审查、追踪和回滚。
- 阶段 7 不接入真实 PostgreSQL：本阶段目标是先建立迁移边界和启动边界，避免在驱动、连接池、凭证、部署变量尚未设计清楚时引入外部运行风险。

本轮验证：

- 文档自检：`git diff -- docs/decisions.md docs/project-status.md`，用于核对决策、状态、风险和下一步是否一致。
- 继承 Task 3 验证结果：`tests/test_health.py` 为 3 passed，`tests/test_migrations.py` 为 2 passed。
- 完整后端 pytest 的已知限制仍存在：当前 Windows 沙箱下依赖 pytest `tmp_path` 的 7 个测试会因 `%TEMP%` 下 `.lock` 创建权限报 `PermissionError`；该限制不是业务断言失败。

如何验证这份改动的效果：

1. 查看 `docs/decisions.md` 末尾，确认存在第 11 条 Alembic 生产 schema 决策。
2. 查看本文件顶部“当前阶段”和“下一步”，确认阶段 7 已收尾，下一步指向 PostgreSQL 驱动、连接池配置和部署环境变量策略。
3. 运行 `git diff -- docs/decisions.md docs/project-status.md docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`，确认本轮只有文档状态与计划勾选变更。

当前遗留问题、风险和未完成项：

- 真实 PostgreSQL 尚未接入；驱动选择、连接池参数、部署环境变量、凭证管理和迁移演练仍未完成。
- 应用启动路径尚未对非 SQLite 环境执行迁移版本检查或 fail-fast，这应在下一阶段设计。
- 完整后端 pytest 在当前沙箱下仍受 Temp 权限限制；后续如果需要全量验证，应在具备正常 Temp 权限的环境或提升权限后运行。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮修改文档：`docs/decisions.md`、`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-migration-readiness.md`。
- 本轮未修改后端或前端运行时代码。

状态自检：

- 状态一致：阶段 7 已完成 Alembic 配置、初始 runtime migration、SQLite 启动边界和迁移决策文档。
- 风险一致：真实 PostgreSQL、连接池、部署变量、凭证和迁移演练仍未接入。
- 下一步一致：唯一下一步是准备 PostgreSQL 驱动、连接池配置和部署环境变量策略。

下一步唯一任务：准备下一阶段 PostgreSQL 驱动、连接池配置和部署环境变量策略；仍不接入真实支付、物流或 LLM。

## 阶段 8 Strategy：PostgreSQL Driver, Pool, and Environment Strategy（2026-06-26）

阶段 8 的策略准备已完成：真实 PostgreSQL 接入前的驱动选择、连接池配置项、部署环境变量、凭证注入边界和迁移检查策略已经写入工程计划、关键决策和独立执行计划。当前完成的是策略冻结，不是接入真实 PostgreSQL。

已完成内容：

- 修改 `docs/plan.md`，新增阶段 8：PostgreSQL 驱动、连接池与部署环境策略。
- 修改 `docs/decisions.md`，新增第 12 条决策：PostgreSQL 接入前先冻结驱动、连接池和环境变量策略。
- 新增 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`，写清后续实现的驱动、环境变量、连接池、迁移检查、验证和风险。
- 修改 `docs/project-status.md` 顶部当前阶段和下一步，确保状态文档能直接查到当前进度。

关键设计决策与原因：

- PostgreSQL 驱动优先选择 `psycopg[binary]`，但本轮不修改 `backend/pyproject.toml`：当前任务是策略准备，先把依赖边界和连接 URL 形态写清，避免在未设计迁移检查前引入真实外部数据库运行路径。
- 连接池配置集中放在 `CUSTOMER_AGENT_` 前缀环境变量下：`CUSTOMER_AGENT_DB_POOL_SIZE`、`CUSTOMER_AGENT_DB_MAX_OVERFLOW`、`CUSTOMER_AGENT_DB_POOL_TIMEOUT_SECONDS`、`CUSTOMER_AGENT_DB_POOL_RECYCLE_SECONDS` 和 `CUSTOMER_AGENT_DB_POOL_PRE_PING` 分别用于控制稳定连接数、突发连接数、等待超时、旧连接回收和连接存活检查。
- `CUSTOMER_AGENT_DATABASE_URL` 继续作为唯一数据库 URL 入口：它用于区分本地 SQLite、CI SQLite 和未来 PostgreSQL 部署，生产凭证只能通过部署密钥或环境变量注入，不能进入仓库。
- 非 SQLite 启动必须增加 Alembic 迁移版本检查：审批单、执行幂等键、审计事件和指标事件是可审计证据链，应用不能在未知或落后的 schema 上继续服务。

本轮验证：

- 文档自检：`git diff -- docs/plan.md docs/decisions.md docs/project-status.md docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`，确认本轮只改文档与策略计划。
- Git 状态检查：`git status --short`，确认变更范围为 `docs/plan.md`、`docs/decisions.md`、`docs/project-status.md` 和新增策略计划文件；命令仍会提示 pytest 临时目录权限 warning。
- 本轮未运行后端或前端测试，因为没有修改运行时代码、依赖或测试代码。

如何验证这份改动的效果：

1. 查看 `docs/plan.md` 末尾，确认阶段 8 已定义任务和验收条件。
2. 查看 `docs/decisions.md` 末尾，确认第 12 条决策解释了为什么 PostgreSQL 接入前要先冻结驱动、连接池和环境变量策略。
3. 查看 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`，确认后续实现任务从配置字段开始，而不是直接连接真实 PostgreSQL。
4. 查看本文件顶部“当前阶段”和“下一步”，确认下一步唯一任务是新增 PostgreSQL 配置字段与测试，并保持 SQLite 默认路径。

当前遗留问题、风险和未完成项：

- 真实 PostgreSQL 尚未接入，`psycopg[binary]` 依赖尚未加入，连接池配置字段也尚未进入 `Settings`。
- 非 SQLite 启动迁移检查尚未实现；任何 PostgreSQL 环境在实现前都不应承载服务流量。
- 没有真实 PostgreSQL 服务用于集成测试，后续需要决定是否引入本地 Docker、CI service container 或仅先做 URL shape 与 Alembic 状态检查测试。
- 当前 Windows 沙箱仍存在 pytest 临时目录权限 warning；若后续需要完整后端回归，可能需要正常 Temp 权限或提升权限环境。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮修改文档：`docs/plan.md`、`docs/decisions.md`、`docs/project-status.md`。
- 本轮新增文档：`docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`。
- 本轮未修改后端或前端运行时代码。

状态自检：

- 状态一致：阶段 8 策略准备已完成，但真实 PostgreSQL 仍未接入。
- 风险一致：驱动依赖、连接池设置、迁移检查和真实 PostgreSQL 集成测试仍留给后续任务。
- 下一步一致：唯一下一步是按策略计划执行 Task 1，新增 PostgreSQL 配置字段与测试，保持 SQLite 为默认运行路径。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md` 执行 Task 1，新增 PostgreSQL 配置字段与测试，但仍保持 SQLite 为默认运行路径，不连接真实 PostgreSQL。

## 阶段 8 Task 1：PostgreSQL Configuration Fields（2026-06-26）

阶段 8 的第一个实现任务已完成：后端 `Settings` 现在暴露 PostgreSQL 连接池相关配置字段，并有测试覆盖默认值和环境变量覆盖。当前仍保持 SQLite 为默认运行路径，没有连接真实 PostgreSQL，也没有改变 SQLAlchemy engine 创建逻辑。

已完成内容：

- 新增 `backend/tests/test_config.py`，覆盖数据库 URL 默认值、连接池字段默认值，以及 `CUSTOMER_AGENT_` 环境变量覆盖行为。
- 修改 `backend/src/customer_agent/core/config.py`，新增 `db_pool_size`、`db_max_overflow`、`db_pool_timeout_seconds`、`db_pool_recycle_seconds` 和 `db_pool_pre_ping`。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`，标记 Task 1 已完成。
- 更新 `docs/project-status.md`，记录本轮实现、验证、风险和下一步。

关键设计决策与原因：

- `db_pool_size` 用于定义未来 PostgreSQL steady-state 连接数，先给出保守默认值 `5`，避免后续实现时在数据库边界硬编码连接池容量。
- `db_max_overflow` 用于定义突发连接容量，默认 `10`，让后续 PostgreSQL engine 分支可以处理短时请求峰值，但不会无限制打开连接。
- `db_pool_timeout_seconds` 用于定义连接池耗尽时的等待上限，默认 `30` 秒；它的作用是让服务在数据库连接不可用时可失败、可观测，而不是无限挂起。
- `db_pool_recycle_seconds` 用于定义连接回收周期，默认 `1800` 秒；它为未来处理旧连接、网络中断或数据库侧连接回收预留明确配置入口。
- `db_pool_pre_ping` 用于定义连接取用前的存活检查，默认 `true`；它能帮助未来 PostgreSQL pooled connection 在连接过期时更早恢复。
- 本轮只增加配置字段，不把这些字段接入 `create_engine_for_url()`：这是为了遵守 Task 1 的边界，先固定配置契约，后续 Task 2 再接入 PostgreSQL driver 和 engine branch。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_config.py`，2 failed，失败原因是 `Settings` 缺少 `db_pool_size` 等字段，符合 TDD 预期。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_config.py`，2 passed，1 个 pytest cache 写入 warning。
- 相邻回归：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_config.py tests/test_health.py`，5 passed，1 个 pytest cache 写入 warning。
- 完整后端 pytest 尝试：设置 workspace 内临时目录后运行 `$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest`，41 passed，7 errors；失败点仍是 pytest `tmp_path` setup 扫描临时目录时报 `PermissionError`，不是业务断言失败。本轮生成的 `backend/customer_agent.db` 和 `backend/.pytest-run-tmp` 已清理。
- 本轮未运行前端测试，因为没有修改前端代码。

如何验证这份改动的效果：

1. 运行 `backend/tests/test_config.py`，确认默认配置和环境变量覆盖均通过。
2. 查看 `backend/src/customer_agent/core/config.py`，确认新增字段只存在于 `Settings`，没有改变 `database_url` 默认值。
3. 设置 `CUSTOMER_AGENT_DB_POOL_SIZE` 等环境变量后实例化 `Settings()`，确认配置值会被 pydantic settings 正确解析。

当前遗留问题、风险和未完成项：

- `psycopg[binary]` 尚未加入依赖，真实 PostgreSQL 仍未接入。
- 新增连接池字段尚未接入 `create_engine_for_url()`；这是下一步 Task 2 的范围。
- 非 SQLite 启动迁移检查尚未实现；任何 PostgreSQL 环境在 Task 3 完成前仍不应承载服务流量。
- 当前 Windows 沙箱仍存在 pytest cache / 临时目录权限问题；目标测试和相邻回归已通过，完整后端 pytest 未能跑完。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增测试文件：`backend/tests/test_config.py`。
- 本轮修改实现文件：`backend/src/customer_agent/core/config.py`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`。

状态自检：

- 状态一致：阶段 8 Task 1 已完成，新增的是配置字段与测试，不是 PostgreSQL runtime 接入。
- 风险一致：驱动依赖、engine 分支、迁移检查和真实 PostgreSQL 集成测试仍未完成。
- 下一步一致：唯一下一步是执行 Task 2，新增 PostgreSQL driver dependency 和 engine branch，同时保持 SQLite 行为不变。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md` 执行 Task 2，新增 PostgreSQL driver dependency 和 engine branch；仍不接入真实支付、物流或 LLM。

## 阶段 8 Task 2：PostgreSQL Driver Dependency and Engine Branch（2026-06-26）

阶段 8 的第二个实现任务已完成：后端依赖声明中新增 PostgreSQL DBAPI driver，数据库 engine 创建边界现在能区分 SQLite 和非 SQLite URL。当前仍未连接真实 PostgreSQL，也没有引入真实支付、物流或 LLM。

已完成内容：

- 新增 `backend/tests/test_database_engine_config.py`，覆盖 `psycopg[binary]` 依赖声明、PostgreSQL URL 下的连接池参数传递，以及 SQLite URL 仍只使用本地 `check_same_thread=False`。
- 修改 `backend/pyproject.toml`，新增 `psycopg[binary]>=3.2,<4.0` 依赖声明。
- 修改 `backend/src/customer_agent/core/database.py`，让 `create_engine_for_url()` 在 SQLite URL 下保留原本本地参数，在非 SQLite URL 下从 `Settings` 读取连接池配置并传给 SQLAlchemy `create_engine()`。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`，标记 Task 2 已完成。
- 更新 `docs/project-status.md` 顶部当前下一步和本任务收尾记录。

关键设计决策与原因：

- `psycopg[binary]` 只作为后端依赖声明加入：它是未来 `postgresql+psycopg://...` URL 的 DBAPI driver 边界，但本轮没有创建真实 PostgreSQL 连接，也没有要求本地立即安装新依赖。
- `create_engine_for_url()` 新增可选 `settings` 参数：测试可以传入明确配置并验证 engine 参数，不需要依赖真实环境变量或真实 PostgreSQL 服务。
- SQLite 分支继续只传 `connect_args={"check_same_thread": False}`：这是本地 SQLite MVP bootstrap 和测试所需的行为，不能被 PostgreSQL 连接池配置污染。
- 非 SQLite 分支传 `pool_size`、`max_overflow`、`pool_timeout`、`pool_recycle` 和 `pool_pre_ping`：这些参数把连接池容量、突发容量、等待上限、旧连接回收和连接健康检查集中收口到数据库边界，避免业务模块私自配置连接。
- 当前不做 Alembic head 检查：迁移状态检查是 Task 3 的范围，本轮只完成 driver dependency 和 engine branch。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_database_engine_config.py`，2 failed、1 passed；失败原因为缺少 `psycopg[binary]` 依赖声明和 `create_engine_for_url()` 不支持 `settings` 参数，符合 TDD 预期。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_database_engine_config.py tests/test_config.py`，5 passed，1 个 pytest cache 写入 warning。
- 相邻 SQLite 持久化回归尝试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_persistence_database.py`，2 errors；失败发生在 pytest `tmp_path` setup 创建 `.lock`，不是业务断言失败。
- `--basetemp` 复验尝试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_persistence_database.py --basetemp .pytest-basetemp`，仍因 pytest 临时目录权限 `PermissionError` 失败。

如何验证这份改动的效果：

1. 运行 `backend/tests/test_database_engine_config.py`，确认依赖声明、PostgreSQL engine 参数和 SQLite engine 参数契约。
2. 查看 `backend/src/customer_agent/core/database.py`，确认 SQLite 分支和非 SQLite 分支分离。
3. 查看 `backend/pyproject.toml`，确认存在 `psycopg[binary]>=3.2,<4.0`。
4. 在具备正常 pytest 临时目录权限的环境中运行 `backend/tests/test_persistence_database.py`，确认 SQLite 持久化回归不受影响。

当前遗留问题、风险和未完成项：

- 当前本地 `.venv` 尚未安装 `psycopg`，本轮只是依赖声明；如果后续要真实构造 PostgreSQL engine，需要先安装依赖。
- 非 SQLite 启动迁移检查尚未实现；任何 PostgreSQL 环境在 Task 3 完成前仍不应承载服务流量。
- 没有真实 PostgreSQL 服务用于集成测试；本轮通过 monkeypatch 验证 engine 参数，没有发起网络连接。
- 当前 Windows 沙箱仍存在 pytest 临时目录权限问题，导致使用 `tmp_path` 的相邻测试无法完成 setup。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增测试文件：`backend/tests/test_database_engine_config.py`。
- 本轮修改实现文件：`backend/src/customer_agent/core/database.py`。
- 本轮修改依赖声明：`backend/pyproject.toml`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`。

状态自检：

- 状态一致：阶段 8 Task 2 已完成，新增的是 driver dependency 和 engine branch，不是真实 PostgreSQL 接入。
- 风险一致：真实 PostgreSQL 服务、迁移状态检查、依赖安装和完整 tmp_path 回归仍未完成。
- 下一步一致：唯一下一步是执行 Task 3，新增非 SQLite 启动迁移状态检查。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md` 执行 Task 3，新增非 SQLite 启动迁移状态检查；仍不接入真实支付、物流或 LLM。

## 阶段 8 Task 3：Migration State Check for Non-SQLite Startup（2026-06-26）

阶段 8 的第三个实现任务已完成：应用启动时现在会在 SQLite 本地模式下跳过迁移状态检查，在非 SQLite 环境下读取 Alembic head 和数据库 `alembic_version`，如果数据库 schema 不在 Alembic head 就 fail-fast。当前仍未连接真实 PostgreSQL，也没有引入真实支付、物流或 LLM。

已完成内容：

- 新增 `backend/tests/test_database_migration_state.py`，覆盖 SQLite 跳过迁移检查、非 SQLite revision 匹配通过、非 SQLite revision 落后时报错。
- 修改 `backend/tests/test_health.py`，新增 `create_app()` 会调用数据库 schema readiness 检查的回归测试。
- 修改 `backend/src/customer_agent/core/database.py`，新增 `DatabaseMigrationError`、`is_sqlite_database_url()`、`get_alembic_head_revision()`、`get_database_current_revision()` 和 `ensure_database_schema_ready()`。
- 修改 `backend/src/customer_agent/main.py`，在 `create_app()` 中调用 `ensure_database_schema_ready()`。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`，标记 Task 3 已完成。
- 更新 `docs/project-status.md` 顶部当前下一步和本任务收尾记录。

关键设计决策与原因：

- SQLite 继续跳过 Alembic 状态检查：本地 MVP bootstrap 和测试仍依赖 `Base.metadata.create_all` 的轻量路径，不能被生产迁移检查破坏。
- 非 SQLite 必须检查 Alembic head：PostgreSQL 或任何长期运行数据库承载审批单、幂等键、审计事件和指标事件，这些都是高风险动作证据链，schema 落后时继续服务会造成审计语义不可靠。
- `DatabaseMigrationError` 是明确的启动失败信号：它把“数据库不可安全服务”与普通 SQLAlchemy 查询错误区分开，便于后续部署日志和健康检查定位。
- 测试使用内存 SQLite 模拟 `alembic_version`：这样可以验证 migration state 逻辑，不需要真实 PostgreSQL 服务、真实凭证或网络连接。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_database_migration_state.py tests/test_health.py`，collection error，失败原因是 `customer_agent.core.database` 尚无 `DatabaseMigrationError` 等迁移检查 API，符合 TDD 预期。
- 目标测试：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_database_migration_state.py tests/test_health.py`，7 passed，1 个 pytest cache 写入 warning。
- 相邻配置和 engine 回归：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_database_engine_config.py tests/test_config.py`，5 passed，1 个 pytest cache 写入 warning。

如何验证这份改动的效果：

1. 运行 `backend/tests/test_database_migration_state.py`，确认 SQLite 跳过、非 SQLite 匹配通过、非 SQLite 落后失败。
2. 查看 `backend/src/customer_agent/core/database.py`，确认 `ensure_database_schema_ready()` 只对非 SQLite URL 执行 Alembic revision 检查。
3. 查看 `backend/src/customer_agent/main.py`，确认 `create_app()` 在创建 FastAPI app 前调用 `ensure_database_schema_ready()`。
4. 设置非 SQLite URL 时，确保数据库已经执行 `alembic upgrade head`，否则启动应抛出 `DatabaseMigrationError`。

当前遗留问题、风险和未完成项：

- 当前本地没有真实 PostgreSQL 服务，Task 3 只通过内存 SQLite 模拟 `alembic_version` 验证逻辑。
- 当前本地 `.venv` 尚未安装 `psycopg`，真实 PostgreSQL URL 需要安装依赖后才能构造并连接。
- 部署文档、环境变量清单和阶段收尾仍未完成，这是 Task 4 范围。
- 当前 Windows 沙箱仍存在 pytest cache / 临时目录权限 warning，完整后端 pytest 仍可能受 `tmp_path` 权限影响。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增测试文件：`backend/tests/test_database_migration_state.py`。
- 本轮修改测试文件：`backend/tests/test_health.py`。
- 本轮修改实现文件：`backend/src/customer_agent/core/database.py`、`backend/src/customer_agent/main.py`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`。

状态自检：

- 状态一致：阶段 8 Task 3 已完成，新增的是非 SQLite 启动迁移状态检查，不是真实 PostgreSQL 接入。
- 风险一致：真实 PostgreSQL 服务、依赖安装、部署文档和完整 tmp_path 回归仍未完成。
- 下一步一致：唯一下一步是执行 Task 4，补充部署文档与阶段状态收尾。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md` 执行 Task 4，补充部署文档与阶段状态收尾；仍不接入真实支付、物流或 LLM。

## 阶段 8 Task 4：Deployment Documentation and Status Closeout（2026-06-26）

阶段 8 的部署文档与状态收尾已完成：PostgreSQL 接入前的驱动、连接池、环境变量、密钥注入、迁移顺序、启动失败策略和当前限制已经写入文档。当前仍未接入真实 PostgreSQL，也没有引入真实支付、物流或 LLM。

已完成内容：

- 新增 `docs/postgresql-deployment.md`，记录 PostgreSQL 部署准备、环境变量、连接池参数、迁移顺序、验证命令和失败策略。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`，标记 Task 4 已完成。
- 更新 `docs/project-status.md` 顶部当前阶段和下一步，并新增本 Task 4 收尾记录。

关键设计决策与原因：

- `CUSTOMER_AGENT_DATABASE_URL` 是唯一数据库 URL 入口：它用于统一本地 SQLite、CI SQLite 和未来 PostgreSQL 部署路径，避免业务模块私自读取数据库配置。
- 真实 PostgreSQL 凭证不能进入仓库：数据库 URL 中的密码、host、port、database 名称只能通过部署平台 secrets、环境变量或专用密钥管理系统注入，避免把生产访问能力写进代码历史。
- 部署顺序必须先 `alembic upgrade head` 再启动应用：Task 3 已经让非 SQLite 启动检查 Alembic revision，未迁移数据库会 fail-fast。
- fail-fast 是证据链保护：审批单、执行幂等键、审计事件和指标事件依赖稳定 schema；未知 schema 会让资金与审批相关记录不可审查、不可回滚、不可可信。

本轮验证：

- 文档自检：`docs/postgresql-deployment.md` 已包含 required variables、pool variables、migration order、verification commands、failure policy 和 current limits。
- 继承 Task 3 目标验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_database_migration_state.py tests/test_health.py tests/test_database_engine_config.py tests/test_config.py`，12 passed，1 个 pytest cache 写入 warning。
- 本轮只修改文档与状态，未新增运行时代码。

如何验证这份改动的效果：

1. 查看 `docs/postgresql-deployment.md`，确认没有真实 DSN、密码或部署密钥。
2. 查看 `docs/postgresql-deployment.md` 的 `Migration Order`，确认 PostgreSQL 部署顺序是先迁移再启动。
3. 查看本文件顶部“当前阶段”和“下一步”，确认阶段 8 已收尾，下一步转向真实 PostgreSQL 集成测试环境方案。
4. 运行目标后端测试集合，确认配置、engine 分支、迁移状态检查和 health 回归仍通过。

当前遗留问题、风险和未完成项：

- 尚无真实 PostgreSQL 服务、Docker compose 或 CI service container。
- 当前 `.venv` 不一定已安装新声明的 `psycopg[binary]`；真实 PostgreSQL engine 构造前需要安装依赖。
- 连接池默认值仍是学习型 MVP 初始值，尚未经过负载测试。
- 当前 Windows 沙箱仍存在 pytest cache / 临时目录权限 warning，完整后端 pytest 可能被 `tmp_path` 权限问题阻塞。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增文档：`docs/postgresql-deployment.md`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-driver-pool-env-strategy.md`。
- 本轮未修改后端或前端运行时代码。

状态自检：

- 状态一致：阶段 8 已完成配置字段、driver dependency、engine branch、非 SQLite 迁移检查和部署文档收尾。
- 风险一致：真实 PostgreSQL 服务、依赖安装、连接池调优和完整 tmp_path 回归仍未完成。
- 下一步一致：唯一下一步是准备真实 PostgreSQL 集成测试环境方案。

下一步唯一任务：准备真实 PostgreSQL 集成测试环境方案，决定使用本地 Docker、CI service container，或继续仅做 mocked URL / Alembic 状态测试；仍不接入真实支付、物流或 LLM。

## PostgreSQL 集成测试环境方案（2026-06-26）

真实 PostgreSQL 集成测试环境方案已完成：本项目将先使用本地 Docker Compose 作为 opt-in 验证路径；默认后端 `pytest` 和现有 CI gate 继续使用 SQLite 与 mocked URL / Alembic 状态测试，不要求 Docker 或外部数据库。

已完成内容：

- 新增 `docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md`，记录真实 PostgreSQL 集成测试环境选择、非目标、环境变量形态、测试契约和后续任务拆分。
- 更新 `docs/decisions.md`，新增第 13 条决策：PostgreSQL 集成测试先走本地 Docker Compose。
- 更新 `docs/project-status.md` 顶部当前阶段和下一步，确保状态文档能直接查到当前方案和唯一后续任务。

关键设计决策与原因：

- 选择本地 Docker Compose 作为第一条真实 PostgreSQL 集成测试路径：它能验证真实 `psycopg` driver、SQLAlchemy engine 分支、Alembic migration、启动 schema check 和持久化 repository 行为，比 mocked URL 更接近未来部署。
- 默认 `pytest` 不依赖 Docker：这保留了当前快速、稳定、无外部服务的开发和 CI 门禁，避免每次普通后端测试都被容器环境影响。
- CI service container 后置：仓库当前没有明确 CI workflow，先接 CI service container 会把 CI 平台选择和 PostgreSQL 测试环境选择混在一起；等 CI 形态固定后再把同一测试契约迁入 CI。
- 使用 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` 作为未来 opt-in 测试 URL：它与 runtime 的 `CUSTOMER_AGENT_DATABASE_URL` 区分开，避免集成测试误改开发默认数据库配置。

本轮验证：

- 文档自检：确认新方案包含 decision、non-goals、environment shape、test contract、implementation tasks 和 self-review。
- 状态自检：`docs/project-status.md` 顶部当前阶段与本节收尾记录一致，下一步唯一任务已更新为新增 opt-in 本地 PostgreSQL Docker Compose 测试环境。
- 本轮只修改文档和状态，未修改后端或前端运行时代码，因此未运行后端 `pytest`、前端 `pnpm test` 或 `pnpm build`。

如何验证这份改动的效果：

1. 查看 `docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md`，确认方案选择是本地 Docker Compose 先行、CI service container 后置、默认测试继续 mocked/SQLite。
2. 查看 `docs/decisions.md` 第 13 条，确认该选择已经作为关键设计决策记录。
3. 查看本文件顶部“当前阶段”和“下一步”，确认下一步唯一任务已经从“准备方案”推进到“新增 opt-in 本地 PostgreSQL Docker Compose 测试环境”。

当前遗留问题、风险和未完成项：

- 尚未创建 `backend/docker-compose.postgres-test.yml`，真实 PostgreSQL 容器还不能通过仓库命令启动。
- 尚未新增 `postgres_integration` pytest marker 或真实 PostgreSQL 集成测试文件。
- 当前 `.venv` 不一定已安装 `psycopg[binary]`；真实 PostgreSQL 集成测试前需要确认依赖安装。
- 当前 Windows 沙箱仍存在 pytest cache / 临时目录权限 warning，完整后端 pytest 可能被 `tmp_path` 权限问题阻塞。
- 工作区仍包含未跟踪的 `backend/customer_agent.db`，它看起来是本地 SQLite runtime 产物；本轮未删除或修改该文件。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增文档：`docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md`。
- 本轮修改文档：`docs/decisions.md`、`docs/project-status.md`。
- 本轮未修改后端或前端运行时代码。

状态自检：

- 状态一致：方案已完成，但 Docker Compose 文件、pytest marker 和真实 PostgreSQL 测试尚未实现。
- 风险一致：真实 PostgreSQL 服务、依赖安装、CI service container 和完整 tmp_path 回归仍未完成。
- 下一步一致：唯一下一步是执行集成测试环境计划 Task 1，新增 opt-in 本地 PostgreSQL Docker Compose 测试环境。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md` 执行 Task 1，新增 opt-in 本地 PostgreSQL Docker Compose 测试环境；仍不接入真实支付、物流或 LLM，也不提交真实数据库凭证。

## PostgreSQL 集成测试环境 Task 1：Opt-In Local Docker Compose（2026-06-26）

PostgreSQL 集成测试环境 Task 1 已完成：仓库现在包含一个 opt-in 的本地 PostgreSQL Docker Compose 测试环境，用于后续真实 PostgreSQL integration test。默认后端 `pytest` 仍不依赖 Docker，也不会自动连接真实 PostgreSQL。

已完成内容：

- 新增 `backend/docker-compose.postgres-test.yml`，定义本地 `postgres-test` 服务，使用 `postgres:16`、端口 `55432:5432`、健康检查和命名 volume。
- 更新 `docs/postgresql-deployment.md`，记录本地集成测试环境的 disposable 账号、连接 URL 形态、启动/停止命令、volume 清理命令和默认测试不依赖 Docker 的边界。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md`，将 Task 1 的复选框标记为完成。
- 更新 `docs/project-status.md` 顶部当前阶段和下一步，确保状态文档能直接查到本轮结果。

关键设计决策与原因：

- `postgres-test` 使用 PostgreSQL 16：它为后续验证真实 `psycopg` driver、SQLAlchemy engine 分支、Alembic migration 和启动 schema check 提供本地真实数据库，但不改变默认 SQLite 开发路径。
- 使用 `55432:5432`：这样可以降低与开发者本机已有 PostgreSQL `5432` 服务冲突的概率，避免本地测试环境覆盖或干扰用户已有数据库。
- 使用命名 volume `customer_agent_postgres_test_data`：重复启动时数据库状态可保留，便于复现 migration 与持久化问题；需要全新数据库时通过 `docker compose -f docker-compose.postgres-test.yml down -v` 显式清理。
- Compose 文件中的 `customer_agent_local_only` 是 disposable local-only 测试密码：它只用于本地容器测试，不是 staging 或 production 凭证，不能用于真实部署。

本轮验证：

- Docker Compose 文件语法与内容自检：确认存在 `postgres-test` 服务、`postgres:16` 镜像、`55432:5432` 端口映射、healthcheck 和命名 volume。
- 文档自检：`docs/postgresql-deployment.md` 已记录启动、停止、volume 清理和默认测试不依赖 Docker 的说明。
- 离线 Compose 解析：`docker compose -f docker-compose.postgres-test.yml config` 通过，输出包含 `postgres-test`、`postgres:16`、`55432` 端口和 `customer_agent_postgres_test_data` volume。
- Docker 生命周期验证尝试：`docker compose -f docker-compose.postgres-test.yml up -d; docker compose -f docker-compose.postgres-test.yml ps; docker compose -f docker-compose.postgres-test.yml down` 失败，原因是 Docker Desktop Linux engine pipe 不存在：`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.` 这表示当前机器 Docker daemon 未运行或不可用。
- 本轮未修改后端或前端运行时代码，未运行后端 `pytest`、前端 `pnpm test` 或 `pnpm build`。
- 容器生命周期仍需在 Docker Desktop 启动后复验：若本机 Docker 可用，可运行 `docker compose -f docker-compose.postgres-test.yml up -d`、`ps` 和 `down` 验证容器生命周期。

如何验证这份改动的效果：

1. 查看 `backend/docker-compose.postgres-test.yml`，确认 `postgres-test` 服务使用 `postgres:16`，并监听本地 `55432`。
2. 查看 `docs/postgresql-deployment.md` 的 `Local Integration Test Environment`，确认里面只有本地 disposable 测试账号，没有真实 DSN 或生产密钥。
3. 在本机 Docker 可用时运行：

```powershell
Push-Location backend
docker compose -f docker-compose.postgres-test.yml up -d
docker compose -f docker-compose.postgres-test.yml ps
docker compose -f docker-compose.postgres-test.yml down
Pop-Location
```

当前遗留问题、风险和未完成项：

- 尚未新增 `postgres_integration` pytest marker，也尚未新增真实 PostgreSQL 集成测试文件。
- 当前 `.venv` 不一定已安装 `psycopg[binary]`；后续真实 PostgreSQL 测试执行前需要确认依赖安装。
- Docker Compose 文件已通过离线解析，但当前 Docker daemon 不可用，容器生命周期验证尚未完成；首次真实启动还可能需要拉取 `postgres:16` 镜像。
- 当前 Windows 沙箱仍存在 pytest cache / 临时目录权限 warning，完整后端 pytest 可能被 `tmp_path` 权限问题阻塞。
- 工作区仍包含未跟踪的 `backend/customer_agent.db`，它看起来是本地 SQLite runtime 产物；本轮未删除或修改该文件。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增配置：`backend/docker-compose.postgres-test.yml`。
- 本轮修改文档：`docs/postgresql-deployment.md`、`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md`。
- 本轮未修改后端或前端运行时代码。

状态自检：

- 状态一致：Task 1 已完成，新增的是 opt-in 本地 PostgreSQL Docker Compose 测试环境，不是真实生产 PostgreSQL 接入。
- 风险一致：pytest marker、真实 PostgreSQL integration test、依赖安装、CI service container 和完整 tmp_path 回归仍未完成。
- 下一步一致：唯一下一步是执行集成测试环境计划 Task 2，新增 `postgres_integration` pytest marker 和 URL 未设置时的 skip 行为。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md` 执行 Task 2，新增 `postgres_integration` pytest marker 和未设置 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` 时的 skip 行为；仍不接入真实支付、物流或 LLM，也不提交真实数据库凭证。

## PostgreSQL 集成测试环境 Task 2：pytest Marker and Skip Behavior（2026-06-26）

PostgreSQL 集成测试环境 Task 2 已完成：后端 pytest 现在注册了 `postgres_integration` marker，并新增一个 opt-in 集成测试入口；未设置 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` 时，真实 PostgreSQL 测试会跳过而不是失败。

已完成内容：

- 修改 `backend/pyproject.toml`，在 `[tool.pytest.ini_options]` 中新增 `postgres_integration` marker。
- 新增 `backend/tests/test_postgresql_integration.py`，验证 marker 已注册，并验证未设置 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` 时测试会 skip。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md`，将 Task 2 标记为完成。
- 更新 `docs/project-status.md` 顶部当前阶段和下一步，确保状态文档能直接查到本轮结果。

关键设计决策与原因：

- `postgres_integration` marker 用于把真实 PostgreSQL 测试和普通后端测试区分开：默认 `pytest` 不能因为 Docker、PostgreSQL 服务或本地网络不可用而失败。
- `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` 是 opt-in 测试开关：只有显式提供真实 PostgreSQL 测试 URL 时，后续 integration test 才应该连接数据库；这避免误用 runtime 的 `CUSTOMER_AGENT_DATABASE_URL` 或本地 SQLite 默认值。
- URL 未设置时选择 `pytest.skip()` 而不是失败：这保留了当前开发和 CI 的稳定门禁，同时让具备 Docker/PostgreSQL 环境的人可以主动开启真实数据库验证。

本轮验证：

- 红灯验证：`$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py`，结果为 `1 failed, 1 skipped`；失败原因是 `pyproject.toml` 缺少 `markers`，并出现 `PytestUnknownMarkWarning`，符合预期。
- 目标验证：清除 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` 后运行 `$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py`，结果为 `1 passed, 1 skipped`，仍有 pytest cache 写入 warning。
- 本轮未修改前端代码，未运行 `pnpm test` 或 `pnpm build`。

如何验证这份改动的效果：

1. 查看 `backend/pyproject.toml`，确认 `markers` 中存在 `postgres_integration`。
2. 在不设置 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` 的情况下运行：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
Remove-Item Env:\CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL -ErrorAction SilentlyContinue
.venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py
Pop-Location
```

预期结果是 `1 passed, 1 skipped`。

当前遗留问题、风险和未完成项：

- 真实 PostgreSQL migration/startup integration test 尚未实现；当前只是 marker 和 skip 行为。
- 当前 Docker daemon 在本机不可用，Task 1 的容器生命周期验证仍未完成。
- 当前 `.venv` 不一定已安装 `psycopg[binary]`；真实 PostgreSQL 测试执行前需要确认依赖安装。
- 当前 Windows 沙箱仍存在 pytest cache / 临时目录权限 warning，完整后端 pytest 可能被 `tmp_path` 权限问题阻塞。
- 工作区仍包含未跟踪的 `backend/customer_agent.db`，它看起来是本地 SQLite runtime 产物；本轮未删除或修改该文件。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增测试：`backend/tests/test_postgresql_integration.py`。
- 本轮修改配置：`backend/pyproject.toml`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md`。
- 本轮未修改前端代码。

状态自检：

- 状态一致：Task 2 已完成，新增的是 marker 和 skip 行为，不是真实 PostgreSQL 迁移验证。
- 风险一致：真实 PostgreSQL 服务、migration/startup integration test、依赖安装、CI service container 和完整 tmp_path 回归仍未完成。
- 下一步一致：唯一下一步是执行集成测试环境计划 Task 3，验证真实 PostgreSQL migration 和 startup readiness。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md` 执行 Task 3，验证真实 PostgreSQL migration 和 startup readiness；仍不接入真实支付、物流或 LLM，也不提交真实数据库凭证。

## PostgreSQL 集成测试环境 Task 3：Migration and Startup Readiness Contract（2026-06-26）

PostgreSQL 集成测试环境 Task 3 已完成测试契约：后端现在具备 opt-in 的真实 PostgreSQL migration/startup readiness 测试。该测试默认跳过，只有显式设置 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL`，且当前环境安装了 `psycopg` 并指向本地 `127.0.0.1:55432` / `localhost:55432` 测试库时才会执行真实数据库操作。

已完成内容：

- 修改 `backend/tests/test_postgresql_integration.py`，新增 PostgreSQL integration helper：
  - `get_postgres_integration_url()`：读取并校验 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL`。
  - `reset_local_postgres_schema()`：仅对本地 `55432` 测试库执行 schema reset。
  - `run_alembic_upgrade()`：用 opt-in URL 执行 `alembic upgrade head`。
  - `run_backend_python()`：用子进程隔离环境变量并验证 `create_app()` 启动行为。
- 新增真实 PostgreSQL 测试契约：
  - Alembic upgrade 后 `alembic_version` 等于当前 head。
  - migration 后 `create_app()` 能启动。
  - 未 migration 的本地测试库会触发 fail-fast，并在 stderr 中暴露 `DatabaseMigrationError`。
- 更新 `docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md`，将 Task 3 标记为完成。
- 更新 `docs/project-status.md` 顶部当前阶段和下一步，确保状态文档能直接查到本轮结果。

关键设计决策与原因：

- 真实 PostgreSQL 测试仍保持 opt-in：默认 `pytest` 不能依赖 Docker、PostgreSQL 服务或本地网络状态，否则普通开发和 CI 会变得不稳定。
- destructive schema reset 只允许本地 `127.0.0.1:55432` / `localhost:55432`：该测试会执行 `DROP SCHEMA IF EXISTS public CASCADE`，必须限制在 disposable 本地测试库，避免误伤 staging、production 或共享数据库。
- 使用子进程验证 `create_app()`：`customer_agent.core.database` 在 import 时会根据环境变量创建 module-level engine，子进程能确保每个启动测试读取的是当前测试设置的 `CUSTOMER_AGENT_DATABASE_URL`。
- 缺少 `psycopg` 时 skip 而不是报长栈：这能清晰区分“当前测试环境依赖未安装”和“PostgreSQL 服务或迁移逻辑失败”。

本轮验证：

- 默认无 URL 路径：清除 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL` 后运行 `$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py`，结果为 `1 passed, 4 skipped`，仍有 pytest cache 写入 warning。
- 带本地 URL 路径初次尝试：设置 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL='postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test'` 后运行 `pytest -m postgres_integration`，初次结果为 `3 failed, 1 passed, 1 deselected`，失败原因是当前 `.venv` 缺少 `psycopg`。
- 补充 driver 缺失 skip 后复验：同样设置本地 URL 后运行 `pytest -m postgres_integration`，结果为 `4 skipped, 1 deselected`，仍有 pytest cache 写入 warning。
- 相邻回归：清除 URL 后运行 `$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py tests/test_database_migration_state.py tests/test_health.py tests/test_database_engine_config.py tests/test_config.py`，结果为 `13 passed, 4 skipped`，仍有 pytest cache 写入 warning。
- 真实 PostgreSQL 依赖补齐：运行 `.venv\Scripts\python.exe -m pip install "psycopg[binary]>=3.2,<4.0"`，安装 `psycopg 3.3.4`、`psycopg-binary 3.3.4` 和 `tzdata 2026.2`。
- Docker daemon 启动复验：启动 Docker Desktop 后 `docker version` 成功返回 Docker Desktop 4.33.1 / Engine 27.1.1。
- 本地 PostgreSQL 容器复验：`docker compose -f docker-compose.postgres-test.yml up -d` 后 healthcheck 从 `starting` 变为 `healthy`，容器 `customer-agent-postgres-test` 监听 `0.0.0.0:55432->5432/tcp`。
- 真实 integration tests：设置 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL='postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test'` 后运行 `$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py -m postgres_integration`，结果为 `4 passed, 1 deselected`，仍有 pytest cache 写入 warning。
- 指定持久化链路验收：先在真实 PostgreSQL 执行 `alembic upgrade head`，再创建审批单和幂等键；dispose 旧 engine 后新建 engine/session/repository，审批单仍可读回 `loaded_amount=1269`，第一次幂等 reserve 返回 `True`，第二次使用同一 idempotency key 返回 `False`。
- 验证结束后执行 `docker compose -f docker-compose.postgres-test.yml down`，已停止并移除测试容器，保留 volume 供后续复验。
- 本轮未修改前端代码，未运行 `pnpm test` 或 `pnpm build`。

如何验证这份改动的效果：

1. 默认无 PostgreSQL 环境时运行：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
Remove-Item Env:\CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL -ErrorAction SilentlyContinue
.venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py
Pop-Location
```

预期结果是 marker 注册测试通过，真实 PostgreSQL 测试跳过。

2. 本地 Docker PostgreSQL 和 `psycopg` 都可用时运行：

```powershell
Push-Location backend
docker compose -f docker-compose.postgres-test.yml up -d
$env:PYTHONPATH='src'
$env:CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL='postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test'
.venv\Scripts\python.exe -m pytest tests/test_postgresql_integration.py -m postgres_integration
docker compose -f docker-compose.postgres-test.yml down
Pop-Location
```

预期结果是在真实本地 PostgreSQL 上验证 migration、revision 和 startup readiness。

当前遗留问题、风险和未完成项：

- `psycopg[binary]` 已安装到当前本地 `.venv`，但这是本机环境状态；其他机器或重建 `.venv` 后仍需重新安装依赖。
- Docker daemon 已可用并完成过真实验证，但它依赖 Docker Desktop 本机运行状态；后续复验前需要确认 Docker Desktop 已启动。
- 真实 PostgreSQL 测试会清理本地测试库 `public` schema，只能指向 disposable local-only 数据库。
- 当前 Windows 沙箱仍存在 pytest cache / 临时目录权限 warning，完整后端 pytest 可能被 `tmp_path` 权限问题阻塞。
- 工作区仍包含未跟踪的 `backend/customer_agent.db`，它看起来是本地 SQLite runtime 产物；本轮未删除或修改该文件。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮修改测试：`backend/tests/test_postgresql_integration.py`。
- 本轮修改文档：`docs/project-status.md`、`docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md`。
- 本轮未修改前端代码。

状态自检：

- 状态一致：Task 3 已完成测试契约，并已在本地真实 PostgreSQL 上验证 migration、startup readiness、审批单持久化读回和幂等键重复阻断。
- 风险一致：CI service container、跨机器依赖安装、Docker Desktop 可用性和完整 tmp_path 回归仍未完成。
- 下一步一致：唯一下一步是执行集成测试环境计划 Task 4，在 `docs/testing-strategy.md` 记录 CI service container 后续计划。

下一步唯一任务：按 `docs/superpowers/plans/2026-06-26-postgresql-integration-test-environment.md` 执行 Task 4，在 `docs/testing-strategy.md` 记录 CI service container 后续计划；仍不接入真实支付、物流或 LLM，也不提交真实数据库凭证。

## API + 真实 PostgreSQL 退款流程集成验收（2026-06-27）

本轮完成“API + 真实 PostgreSQL 的退款流程集成验收”：新增 opt-in pytest 验收文件，在 Docker PostgreSQL 上通过 ASGI client 调用真实 API，并直接查询 PostgreSQL 表验证审批单、幂等键和审计事件。本轮目标是验证当前已实现能力并明确记录缺口，没有扩展退款状态表、request-level 幂等、Redis、CI、MQ 或前端功能。

已完成内容：

- 新增 `backend/tests/test_refund_e2e_postgresql.py`。
- 每个场景使用独立 `conversation_id` 和独立 PostgreSQL schema reset，不依赖测试执行顺序。
- 每个场景执行前通过 Alembic `upgrade head` 初始化真实 PostgreSQL schema。
- 每个场景通过 API 响应和 PostgreSQL `approval_requests`、`controlled_execution_keys`、`audit_events` 记录做双重断言。
- 重建场景会重新加载 app/session/repository 后读取审批、审计和幂等记录，并再次调用 execute 验证重复退款仍被阻断。

覆盖路径与证据：

- A. 低金额退款进入 `ready_to_execute`：`ORD-20260624-1832` 返回 `approval_not_required` 和 `tool_status=ready_to_execute`；PostgreSQL 中没有审批单和幂等键，审计有 `tool.ready`、4 条 `tool.executed`、`input_guard.passed` 和 `output_guard.passed`，没有 `refund.executed`。
- B. 高金额退款创建 pending 审批单：`ORD-20260623-0917` 返回 `approval_pending` 和 `approval_id`；`approval_requests` 保存 `resource_id=ORD-20260623-0917`、`tool_name=execute_refund`、`approval_status=approval_pending`、`args_masked_json` 和 policy citation；审计有 `approval.created`，没有 `refund.executed`。
- C. 审批通过后执行退款：`approve` 返回 `approval_approved`，`execute` 返回 `status=success`、`result.status=refund_executed_mock`、`idempotency_key=execute_refund:{approval_id}`；`controlled_execution_keys` 有且仅有该键，审计有 `approval.approved` 和 `refund.executed`。
- D. 审批拒绝后阻断执行：`reject` 返回 `approval_rejected`，随后 `execute` 返回 `409 approval_not_approved`；PostgreSQL 中没有幂等键，没有 `refund.executed`，审计有 `approval.rejected`。
- E. 同一 approval 连续执行两次：第一次 `execute` 成功，第二次返回 `status=blocked` 和 `block_reason=idempotency_key_reused`；PostgreSQL 中该幂等键仍只有 1 条，审计有 `refund.executed` 和 `refund.blocked`。
- F. 完成审批和执行后重建 app/session/repository：重建后仍可读取 `approval_approved` 审批单、`approval.created` / `approval.approved` / `refund.executed` 审计和 `controlled_execution_keys` 幂等键；重建 app 后再次 `execute` 仍返回 `idempotency_key_reused`。

关键设计决策与原因：

- 继续使用 `postgres_integration` marker 和 `CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL`：真实 PostgreSQL 验收是 opt-in，不影响默认 SQLite / mock 后端测试。
- 测试只允许连接本地 `127.0.0.1:55432` 或 `localhost:55432`：测试会重置 `public` schema，必须限制在 disposable local-only PostgreSQL 测试库。
- 本轮只新增验收测试，不补业务缺口：低金额路径只验收为 `ready_to_execute`；同一用户重复 message 的 request-level 幂等未实现；没有独立 `refunds` 表或退款状态查询入口。
- 测试中重载 app/session/repository：现有数据库 engine 在 import 时创建，重载可以验证服务重建后的持久化读取路径，而不是只验证同一进程内存态。

本轮验证：

- 默认无 PostgreSQL URL：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
Remove-Item Env:\CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL -ErrorAction SilentlyContinue
.venv\Scripts\python.exe -m pytest tests/test_refund_e2e_postgresql.py
Pop-Location
```

结果：`6 skipped, 1 warning`。warning 为既有 pytest cache 写入权限问题，不影响 opt-in 行为判断。

- 真实 Docker PostgreSQL：

```powershell
Push-Location backend
docker compose -f docker-compose.postgres-test.yml up -d
docker compose -f docker-compose.postgres-test.yml ps
$env:PYTHONPATH='src'
$env:CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL='postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test'
.venv\Scripts\python.exe -m pytest tests/test_refund_e2e_postgresql.py -m postgres_integration
docker compose -f docker-compose.postgres-test.yml down
Pop-Location
```

结果：容器 `customer-agent-postgres-test` 为 `healthy`；pytest 结果 `6 passed, 1 warning`。warning 仍为既有 pytest cache 写入权限问题。验收结束后已执行 `docker compose -f docker-compose.postgres-test.yml down`，测试容器和临时网络已移除。

当前真实缺口：

- 低金额路径当前只到 `ready_to_execute` 候选，不代表退款已执行。
- 同一用户重复提交 `/api/agent/message` 的 request-level 幂等尚未实现；当前只验证同一 `approval_id` 的 execution-level 幂等。
- 没有独立 `refunds` 表、退款记录 repository 或 `GET /api/refunds/{refund_id}` 退款状态查询入口；退款结果只能从 execute 响应、幂等键和审计事件推断。
- 审批拒绝后 `execute` 在 API 层返回 `409 approval_not_approved`，不会进入 execution service，因此当前不会记录 `refund.blocked` 审计；本轮按真实行为验收，没有伪装为已实现。
- pytest cache / 临时目录仍存在 Windows 权限 warning。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增测试：`backend/tests/test_refund_e2e_postgresql.py`。
- 本轮更新文档：`docs/project-status.md`。
- 本轮未修改业务代码、前端代码、数据库模型、migration、Redis、CI 或 MQ。
- 工作区仍包含前序未提交改动和未跟踪的 `backend/customer_agent.db` 本地 SQLite runtime 产物；本轮未删除或修改该文件。

状态自检：

- 状态一致：本轮完成的是退款流程 API + 真实 PostgreSQL 集成验收，不是新生产化基础设施扩展。
- 风险一致：退款状态查询、request-level 幂等、低金额真实执行入口和拒绝后 `refund.blocked` 审计仍是明确缺口。
- 下一步一致：唯一下一步是基于验收缺口决定是否进入“退款状态记录与查询入口”设计；确认前不扩展 Redis、CI、MQ、新生产化基础设施或前端功能。

下一步唯一任务：基于本轮验收缺口，决定是否进入“退款状态记录与查询入口”设计；在确认前不要扩展 Redis、CI、MQ、新生产化基础设施或前端功能。

## 退款记录与状态查询最小闭环（2026-06-27）

本轮完成独立退款主记录与状态查询的最小闭环：新增 `refund_records` 表、`RefundRepository`、`GET /api/refunds/{refund_id}`，并在审批通过后的受控退款执行成功时写入 `refund_status=succeeded`。本轮没有实现低金额自动执行、request-level message 幂等、真实支付回调、Redis、CI、MQ 或前端功能。

已完成内容：

- 新增 `RefundStatus`，定义退款状态边界：`ready_to_execute`、`approval_pending`、`approval_rejected`、`executing`、`succeeded`、`blocked`、`failed`。
- 新增 `backend/src/customer_agent/refunds/`，包含退款记录 schema 和 `RefundService`。
- 新增后端 `GET /api/refunds/{refund_id}`，用于按退款主键查询当前退款状态；缺失时返回 `404 refund_not_found`。
- 新增 `refund_records` ORM model 和 `RefundRepository`，支持 `save()`、`get(refund_id)`、`get_by_approval_id(approval_id)`。
- 新增 Alembic migration `20260627_0002_refund_records.py`，创建 `refund_records` 表和必要索引。
- 修改 `ApprovalExecutionService.execute()`：只有 `execute_refund` 成功后才创建退款记录；重复执行命中幂等阻断时不创建第二条退款记录。
- 升级 PostgreSQL E2E：成功执行后断言 `refund_records` 记录存在且 `GET /api/refunds/{refund_id}` 可读；低金额候选、pending 审批和拒绝阻断路径断言不会误创建退款记录。
- 调整部分测试避免 Windows `tmp_path` 权限问题，改为 workspace 内临时 SQLite 文件并显式 dispose engine。

核心文件职责：

- `backend/src/customer_agent/domain/enums.py`：新增 `RefundStatus`，声明退款当前状态枚举。
- `backend/src/customer_agent/refunds/schemas.py`：定义退款记录创建、持久化和 API 响应 schema。
- `backend/src/customer_agent/refunds/service.py`：封装退款查询服务。
- `backend/src/customer_agent/api/refunds.py`：提供 `GET /api/refunds/{refund_id}`。
- `backend/src/customer_agent/persistence/models.py`：新增 `RefundRecordRow` ORM 表模型。
- `backend/src/customer_agent/persistence/repositories.py`：新增 `RefundRepository`。
- `backend/src/customer_agent/approval/execution.py`：在受控退款工具执行成功后写入退款记录。
- `backend/migrations/versions/20260627_0002_refund_records.py`：新增退款记录表 migration。
- `backend/tests/test_refund_persistence.py`、`backend/tests/test_refunds_api.py`、`backend/tests/test_refund_e2e_postgresql.py`：覆盖 repository、API 和真实 PostgreSQL E2E。

关键设计决策与原因：

- `approval_status` 只表示人工是否允许高风险退款继续执行；它不表示退款是否已经发生。
- `refund_status` 是退款当前状态的主记录来源；`GET /api/refunds/{refund_id}` 只读取 `refund_records`，不从审计事件推断当前状态。
- `audit_events` 保留为证据链，记录 `approval.created`、`approval.approved`、`refund.executed`、`refund.blocked` 等事实；它解释状态变化，但不替代状态表。
- `controlled_execution_keys` 仍负责 execution-level 幂等；`refund_records.idempotency_key` 只是把退款记录与幂等键绑定，便于审计和回查。
- 低金额路径本轮不创建退款记录：当前低金额仍只到 `ready_to_execute` 候选，不能伪装成已退款。
- pending / rejected 审批本轮不创建退款记录：只有真实受控执行成功才创建 `succeeded` 退款记录，避免把审批单误当退款单。

本轮验证：

- 红灯验证：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_refund_persistence.py tests/test_refunds_api.py
Pop-Location
```

初始结果：2 个 collection error，原因是缺少 `RefundStatus`；补部分实现后出现 API amount 序列化为字符串、旧 `tmp_path` 权限问题等红灯，均按最小实现修正。

- 退款 repository / API 目标测试：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_refund_persistence.py tests/test_refunds_api.py
Pop-Location
```

结果：`4 passed, 1 warning`。warning 为既有 pytest cache 写入权限问题。

- migration / persistence 表创建测试：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_migrations.py tests/test_persistence_database.py
Pop-Location
```

结果：`4 passed, 1 warning`。

- 退款审批链本地回归：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_refund_persistence.py tests/test_refunds_api.py tests/test_agent_message_api.py tests/test_observability_api.py tests/test_execution_idempotency_persistence.py
Pop-Location
```

结果：`18 passed, 1 warning`。

- PostgreSQL E2E 默认无 URL：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
Remove-Item Env:\CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL -ErrorAction SilentlyContinue
.venv\Scripts\python.exe -m pytest tests/test_refund_e2e_postgresql.py
Pop-Location
```

结果：`6 skipped, 1 warning`，确认真实 PostgreSQL 验收仍保持 opt-in。

- 真实 Docker PostgreSQL E2E：

```powershell
Push-Location backend
docker compose -f docker-compose.postgres-test.yml up -d
docker compose -f docker-compose.postgres-test.yml ps
$env:PYTHONPATH='src'
$env:CUSTOMER_AGENT_POSTGRES_INTEGRATION_URL='postgresql+psycopg://customer_agent:customer_agent_local_only@127.0.0.1:55432/customer_agent_test'
.venv\Scripts\python.exe -m pytest tests/test_refund_e2e_postgresql.py -m postgres_integration
docker compose -f docker-compose.postgres-test.yml down
Pop-Location
```

结果：容器 `customer-agent-postgres-test` 为 `healthy`；pytest 结果 `6 passed, 1 warning`；验收后已停止并移除测试容器和临时网络。

如何验证这份改动的效果：

1. 审批通过后执行高金额退款，读取 `execute` 响应中的 `result.refund_id`。
2. 调用 `GET /api/refunds/{refund_id}`，应返回 `refund_status=succeeded`、`approval_id`、`idempotency_key`、`order_id`、`amount` 和 `executed_at`。
3. 重复调用同一 approval 的 `execute`，应返回 `idempotency_key_reused`，且 `refund_records` 仍只有一条。
4. 对低金额 `ready_to_execute`、pending 审批和 rejected 审批路径，确认不会创建 `refund_records`。

当前遗留问题、风险和未完成项：

- 低金额退款仍只进入 `ready_to_execute`，没有用户确认后的低金额执行入口。
- request-level message 幂等仍未实现；重复 `/api/agent/message` 仍可能创建不同审批。
- 真实支付回调、支付渠道退款单号、失败补偿、重试和人工修复流程未实现。
- 当前 `refund_status=executing/failed/blocked` 只是状态枚举预留，最小闭环只在成功执行时落 `succeeded`。
- 没有按 `order_id` 或 `conversation_id` 查询退款列表；当前只支持 `GET /api/refunds/{refund_id}`。
- 前端尚未展示退款详情；本轮只完成后端 API 和持久化。
- pytest cache / 部分旧临时目录仍存在 Windows 权限 warning。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增后端文件：`backend/src/customer_agent/refunds/__init__.py`、`backend/src/customer_agent/refunds/schemas.py`、`backend/src/customer_agent/refunds/service.py`、`backend/src/customer_agent/api/refunds.py`。
- 本轮新增 migration：`backend/migrations/versions/20260627_0002_refund_records.py`。
- 本轮新增测试：`backend/tests/test_refund_persistence.py`、`backend/tests/test_refunds_api.py`。
- 本轮修改核心文件：`backend/src/customer_agent/domain/enums.py`、`backend/src/customer_agent/persistence/models.py`、`backend/src/customer_agent/persistence/repositories.py`、`backend/src/customer_agent/approval/execution.py`、`backend/src/customer_agent/main.py`。
- 本轮升级测试：`backend/tests/test_refund_e2e_postgresql.py`、`backend/tests/test_migrations.py`、`backend/tests/test_persistence_database.py`、`backend/tests/test_execution_idempotency_persistence.py`。
- 本轮未修改前端、Redis、CI、MQ 或真实支付接入。

状态自检：

- 状态一致：退款状态现在有独立 `refund_records` 主记录和查询 API，不再只能从 execute 响应或 audit 推断。
- 风险一致：低金额执行、request-level 幂等、真实支付回调、失败补偿和前端展示仍是后续任务。
- 下一步一致：唯一下一步是决定是否进入“低金额退款执行入口与用户确认边界”设计；确认前不扩展 request-level message 幂等、真实支付回调、Redis、CI、MQ 或前端功能。

下一步唯一任务：决定是否进入“低金额退款执行入口与用户确认边界”设计；在确认前不要扩展 request-level message 幂等、真实支付回调、Redis、CI、MQ 或前端功能。

## 低金额退款用户确认与受控执行闭环（2026-06-27）

本轮完成“低金额退款的用户确认与受控执行闭环”，并把高金额审批通过后的执行路径汇合到同一个退款请求状态机和执行入口。实现范围严格保持在后端最小闭环：没有进入 Redis、MQ、真实支付、前端大改、退货业务或 request-level message 幂等。

已完成内容：

- 新增 `refund_requests` 退款申请主记录，用于承载 `waiting_user_confirmation`、`waiting_approval`、`ready_to_execute`、`executing`、`succeeded`、`failed`、`approval_rejected`、`canceled`、`expired` 等生命周期状态。
- 保留 `refund_records` 作为实际执行结果记录；它只在 `execute_refund` 成功后创建，并通过 `refund_request_id` 关联回退款申请。
- `/api/agent/message` 在低金额退款时创建 `refund_request(status=waiting_user_confirmation)` 并返回 `refund_request_id`、金额、订单、政策依据、过期时间和 `confirmation_hash`。
- `/api/agent/message` 在高金额退款时创建 `refund_request(status=waiting_approval)`，再创建 `approval_requests`，并把两者关联。
- 新增 `POST /api/refunds/{refund_request_id}/confirm`：用户确认后校验会话、确认 hash、过期时间和状态，再进入统一执行入口。
- `POST /api/approvals/{approval_id}/execute` 在审批通过后查找关联的 `refund_request_id`，并委托同一个 `refund_service.execute_request()` 执行。
- 执行幂等键从高金额专用的 `execute_refund:{approval_id}` 升级为统一的 `execute_refund:{refund_request_id}`；低金额确认和高金额审批执行都使用同一幂等主体。
- `GET /api/refunds/{id}` 升级为聚合查询：优先按 `refund_request_id` 返回申请状态、审批状态、执行结果 ID 和幂等键；仍兼容旧的 `refund_id` 查询。
- 新增 Alembic migration `20260627_0003_refund_requests.py`，创建 `refund_requests`，并给 `refund_records`、`controlled_execution_keys` 增加 `refund_request_id`。
- SQLite 本地 bootstrap 增加旧库兼容补列逻辑，只用于本地 SQLite 旧表缺列时补齐；真实 PostgreSQL 仍以 Alembic migration 为准。
- 旧的 `tmp_path` 持久化测试改为 workspace 内临时 SQLite 文件并显式 dispose engine，避免 Windows 临时目录权限导致完整后端测试失败。

核心文件职责：

- `backend/src/customer_agent/refunds/service.py`：负责退款申请创建、确认校验、状态聚合查询、审批状态同步和统一执行入口。
- `backend/src/customer_agent/refunds/schemas.py`：定义退款申请、确认请求、执行响应和聚合状态响应 schema。
- `backend/src/customer_agent/api/refunds.py`：提供 `GET /api/refunds/{id}` 和 `POST /api/refunds/{refund_request_id}/confirm`。
- `backend/src/customer_agent/api/approvals.py`：审批通过/拒绝时同步退款请求状态，审批执行时汇合到统一执行入口。
- `backend/src/customer_agent/orchestrator/mock_agent.py`：在低金额和高金额退款候选阶段创建 `refund_requests`，并把确认信息返回给用户。
- `backend/src/customer_agent/persistence/models.py` / `repositories.py`：新增 `RefundRequestRow`、`RefundRequestRepository`，并为执行记录和幂等键增加 `refund_request_id` 关联。
- `backend/src/customer_agent/core/database.py`：为本地 SQLite 旧库增加最小 schema 兼容补列，避免已有 `customer_agent.db` 因缺列启动失败。
- `backend/tests/test_refund_request_execution.py`：覆盖低金额确认成功、未确认不执行、确认 hash 防篡改、高金额审批后执行汇合、审批拒绝、重复确认/重复执行幂等。

关键设计决策与原因：

- 选择新增 `refund_requests`，不把申请态塞进 `refund_records`：`refund_requests` 表达退款申请生命周期，`refund_records` 表达真实执行结果，避免把“等待确认/等待审批”和“已执行退款”混成同一事实。
- `approval_status` 只表达人工审批事实：审批通过只意味着允许进入 `ready_to_execute`，不表示退款成功；退款是否执行、成功或失败由 `refund_status` 表达。
- `confirmation_hash` 绑定用户确认内容：它把 `refund_request_id`、`order_id`、`amount`、`currency`、`policy_basis` 和 `expires_at` 规范化后计算 hash，用于确认接口防止金额、订单或政策依据被客户端篡改。
- 统一使用 `execute_refund:{refund_request_id}`：低金额用户确认和高金额人工审批都汇合到同一执行幂等键，避免同一退款申请在不同入口重复执行。
- 本轮没有实现 request-level message 幂等：重复发送 `/api/agent/message` 仍可能创建新的退款申请；本轮只保证同一个 `refund_request_id` 的确认/执行幂等。

本轮验证：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_refund_request_execution.py -q
Pop-Location
```

结果：`5 passed`。先确认 RED：新增测试最初因响应缺少 `refund_request` 全部失败；实现后转绿。

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_refund_request_execution.py tests/test_refunds_api.py tests/test_refund_persistence.py tests/test_agent_message_api.py tests/test_execution_idempotency_persistence.py -q
Pop-Location
```

结果：`20 passed`。

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_migrations.py tests/test_persistence_database.py -q
Pop-Location
```

结果：`4 passed`。

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest
Pop-Location
```

结果：`65 passed, 10 skipped, 1 warning`。warning 为既有 pytest cache 目录权限问题，不影响业务断言。完整测试第一次运行时被 Windows 全局 `tmp_path` 权限阻塞；已将相关旧测试改为 workspace 内临时 SQLite 文件后通过。

如何验证这份改动的效果：

1. 对低金额订单 `ORD-20260624-1832` 调用 `/api/agent/message`，响应中应包含 `refund_request.refund_status=waiting_user_confirmation`、`refund_request_id` 和 `confirmation_hash`。
2. 在确认前调用 `GET /api/refunds/{refund_request_id}`，应返回 `refund_status=waiting_user_confirmation` 且 `refund_record_id=null`。
3. 调用 `POST /api/refunds/{refund_request_id}/confirm` 并传入同一 `conversation_id` 与 `confirmation_hash`，应执行退款并返回 `refund_status=succeeded`、`execution_status=success`、`idempotency_key=execute_refund:{refund_request_id}`。
4. 对高金额订单 `ORD-20260623-0917` 调用 `/api/agent/message`，应同时得到 `approval_id` 和 `refund_request_id`；审批通过后调用 `/api/approvals/{approval_id}/execute`，应使用同一个 `execute_refund:{refund_request_id}`。
5. 重复调用 confirm 或 execute，应返回幂等阻断或已有状态，不创建第二条 `refund_records`。

当前遗留问题、风险和未完成项：

- 没有实现 request-level message 幂等；重复发送同一用户消息仍可能创建新的 `refund_requests`。
- 真实支付渠道、真实退款单号、支付回调、失败补偿、重试和人工修复流程仍未实现。
- 前端尚未展示新的用户确认 UI；当前可通过 API 验证完整闭环。
- `POST /api/refunds/{refund_request_id}/cancel` 尚未实现；状态枚举已预留 `canceled`，但本轮没有开放取消入口。
- 确认权限当前以 `conversation_id` 校验为最小边界；未来接入真实用户体系后应扩展为 `user_id/account_id` 授权校验。
- 当前执行入口为了复用现有 `execute_refund` Tool Runtime 门控，在统一服务内以已授权上下文调用；后续如要更严格地区分“用户确认”和“人工审批”，可把 Tool Runtime 的授权原因显式建模。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮新增：`backend/migrations/versions/20260627_0003_refund_requests.py`、`backend/tests/test_refund_request_execution.py`。
- 本轮修改：`backend/src/customer_agent/api/approvals.py`、`backend/src/customer_agent/api/refunds.py`、`backend/src/customer_agent/core/database.py`、`backend/src/customer_agent/domain/enums.py`、`backend/src/customer_agent/orchestrator/mock_agent.py`、`backend/src/customer_agent/orchestrator/schemas.py`、`backend/src/customer_agent/persistence/models.py`、`backend/src/customer_agent/persistence/repositories.py`、`backend/src/customer_agent/refunds/schemas.py`、`backend/src/customer_agent/refunds/service.py`、相关后端测试和 `docs/project-status.md`。
- 工作区仍包含前序未提交改动、未跟踪的本地 SQLite runtime 产物 `backend/customer_agent.db`、PostgreSQL demo log，以及若干 pytest 临时目录权限 warning；本轮未删除或回滚这些既有内容。

状态自检：

- 状态一致：低金额退款现在必须先持久化为 `waiting_user_confirmation`，用户确认后才会执行；高金额审批通过后也汇合到同一退款请求执行入口。
- 风险一致：未进入 Redis、MQ、真实支付、前端大改、退货业务或 request-level message 幂等。
- 下一步一致：唯一下一步应是补最小取消接口或前端确认 UI 二选一；不要顺手扩展真实支付、退货、MQ、Redis 或 message 幂等。

下一步唯一任务：决定是否先实现 `POST /api/refunds/{refund_request_id}/cancel`，还是先做前端最小用户确认 UI；二者确认前不要继续扩展其他业务线。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。
## 最小退款确认 UI（2026-06-27）

本轮工程阶段完成“最小退款确认 UI”的前端落地：现有客服 Agent 单页右侧证据面板新增 `退款确认` 区块，可以展示后端签发的退款申请状态，并在低金额 `waiting_user_confirmation` 场景中通过后端返回并保存的 `conversation_id` 与 `confirmation_hash` 调用确认接口。前端不计算 `confirmation_hash`，不允许修改 `order_id` 或 `amount`，也不复制低金额/高金额退款业务规则；页面只展示后端状态并调用受控 API。

已验收功能：
- `POST /api/agent/message` 响应中的 `refund_request` 会被前端保存为退款确认面板状态。
- 低金额路径展示 `order_id`、`amount`、`refund_request_id`、`refund_status`、`expires_at`、确认按钮、执行结果和幂等键。
- 点击确认退款时只提交 `{ conversation_id, confirmation_hash }` 到 `POST /api/refunds/{refund_request_id}/confirm`。
- 确认按钮在无后端确认凭证、非 `waiting_user_confirmation` 状态或请求进行中时禁用，用于防止重复点击。
- `execution_status=blocked`、`succeeded`、错误状态会在退款确认区块展示；确认后再调用 `GET /api/refunds/{refund_request_id}` 以聚合状态为准。
- 页面刷新后会从 `localStorage` 读取最近的 `refund_request_id`、`conversation_id`、`confirmation_hash`，并通过 `GET /api/refunds/{refund_request_id}` 恢复状态；如果后端返回 404 或不可用，会清理缓存。
- 高金额路径本轮只读展示 `approval_id`、`approval_status` 与 `refund_status`，不新增审批操作界面。

修改过的核心文件及职责：
- `frontend/src/api/client.ts`：新增退款申请摘要、确认请求、确认响应和聚合状态类型；新增 `getRefundStatus()` 与 `confirmRefundRequest()`。这些 client 函数是前端与后端退款闭环的唯一调用边界，保证确认请求不会携带金额或订单号。
- `frontend/src/App.tsx`：新增 `RefundPanelState`、后端响应映射、刷新恢复、确认按钮处理和右侧 `退款确认` UI。`conversation_id` 用于确认范围校验，`confirmation_hash` 用于后端校验用户确认内容没有被前端篡改，`refund_request_id` 用于状态查询和执行幂等边界。
- `frontend/src/App.css`：新增退款确认区块的最小样式，复用现有证据面板视觉体系，避免引入新布局系统。
- `frontend/src/api/client.test.ts`：覆盖 `GET /api/refunds/{refund_request_id}` 与 `POST /api/refunds/{refund_request_id}/confirm` 的真实请求契约。
- `frontend/src/App.test.tsx`：覆盖退款确认区块渲染，以及从后端 agent 响应提取确认范围时只保存后端签发字段、不计算前端 hash。

已执行的测试、构建和检查：
```powershell
Push-Location frontend
pnpm test
Pop-Location
```
结果：`3 passed, 22 tests passed`。先确认 RED：新增测试最初因 `getRefundStatus`、`confirmRefundRequest`、`buildRefundPanelStateFromAgentResponse` 和 UI 区块不存在而失败；实现后转绿。

```powershell
Push-Location frontend
pnpm build
Pop-Location
```
结果：通过，`tsc -b && vite build` 成功。

```powershell
& 'C:\Program Files\Google\Chrome\Application\chrome.exe' --headless --disable-gpu --no-sandbox --dump-dom 'http://127.0.0.1:5173/'
```
结果：DOM 中确认渲染 `退款确认`、`等待退款请求`、`确认退款`。Playwright 自带浏览器二进制未安装，Node REPL 直接启动 Chrome 被沙箱 `spawn EPERM` 拦截，因此改用本机 Chrome headless dump DOM 验证。

关键设计决策与原因：
- 退款确认 UI 放在现有右侧 `evidence-panel`，位于 Guardrails 与 HITL Approval 之间：它属于证据链和受控执行前的用户确认环节，不需要新增路由或重构单页结构。
- 继续使用 React 本地 state 与 `localStorage`，不新增状态管理框架：本阶段只需要保存一个最近退款申请，不值得引入全局 store。
- confirm 请求不携带 `order_id` 或 `amount`：订单、金额、政策依据和 hash 都由后端签发并持久化，前端只回传确认范围，避免把资金动作规则复制到浏览器。
- 高金额审批本轮只读：审批工作台已存在，本阶段目标是退款确认 UI，不扩展审批操作面。

当前遗留问题、风险和未完成项：
- 当前本地 8000 后端进程在连接 PostgreSQL 时超时，导致本轮未完成浏览器中的真实后端点击联调；前端请求契约已用 mock fetch 单测覆盖，后端闭环已由上一阶段 PostgreSQL E2E 覆盖。
- `localStorage` 缓存 `confirmation_hash` 是 MVP 方案，用于刷新后仍可确认；真实登录用户体系接入后，应改为服务端会话或更严格的用户授权恢复策略。
- 前端仍没有 request-level message 幂等；重复发送同一退款消息仍可能创建新的 `refund_request`，这是明确排除项。
- 不包含 Redis、MQ、真实支付、取消退款、真实支付回调或失败补偿。

下一会话应执行的唯一下一步：
- 启动可用的后端数据库环境（SQLite 或本地 PostgreSQL），在浏览器中手工跑通低金额 `refund_request -> waiting_user_confirmation -> 点击确认退款 -> succeeded -> 刷新后恢复 succeeded`。不要在同一阶段扩展取消退款、支付回调、Redis、MQ 或 request-level message 幂等。

当前 git diff / 分支状态：
- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮前端修改：`frontend/src/api/client.ts`、`frontend/src/App.tsx`、`frontend/src/App.css`、`frontend/src/api/client.test.ts`、`frontend/src/App.test.tsx`。
- 本轮文档修改：`docs/project-status.md`。
- 工作区仍包含前序未提交后端、文档、数据库和日志文件；本轮未回滚或删除这些既有改动。

状态自检：
- 状态一致：前端最小退款确认 UI 已实现，测试、构建和 DOM 渲染检查已通过。
- 风险一致：真实浏览器后端联调受当前 PostgreSQL 连接超时阻塞，未声称已完成。
- 下一步一致：下一阶段只做本地真实后端环境下的手工验收，不新增业务范围。

## 退款确认刷新恢复修复（2026-06-27）

本轮修复真实浏览器手工联调中发现的刷新状态丢失问题。根因不是单个 `setState` 覆盖点，而是前端有两个 mount-time 初始化流程并行运行：一个流程从 `localStorage` 读取 `activeRefundRequestId` 并调用 `GET /api/refunds/{refund_request_id}` 恢复退款面板；另一个流程加载普通 case snapshot，并把 snapshot 里的旧 `refund_request` 再次写入退款面板和 `localStorage`。当两者竞态时，后者会覆盖刚恢复的新退款申请，导致刷新后看起来状态被重置。

已完成修复：
- `frontend/src/App.tsx`：明确初始化优先级为“新退款请求响应 > `localStorage` activeRefundRequestId > 无 active id 时的普通 case snapshot”。mount 加载 case snapshot 时，如果本地已有 active refund id，只更新 case、消息、证据和 observability，不允许 snapshot 覆盖退款面板或 `localStorage`。
- `frontend/src/App.tsx`：`localStorage` 只保存 `customer_agent.active_refund_request_id`，不保存完整退款状态、金额、订单号、`conversation_id` 或 `confirmation_hash`。页面刷新后的展示状态必须以后端 `GET /api/refunds/{refund_request_id}` 聚合响应为准。
- `frontend/src/App.tsx`：case snapshot 缺少 `refund_request` 时继续保留当前退款面板，不清空 `localStorage`。
- `frontend/src/App.tsx`：恢复失败时展示明确错误和“清除当前退款申请”动作，不再静默重置。
- `backend/src/customer_agent/refunds/schemas.py`、`backend/src/customer_agent/refunds/service.py`、`backend/src/customer_agent/orchestrator/mock_agent.py`：`confirmation_hash` 仅作为当前本地 Mock 阶段的确认内容绑定凭证，不描述为完整鉴权。对外响应只在低金额 `waiting_user_confirmation` 需要用户确认时暴露；`succeeded`、`expired`、`canceled`、`ready_to_execute`、`waiting_approval` 等状态返回 `null`。
- `frontend/src/api/client.ts`：前端类型同步把退款摘要里的 `confirmation_hash` 视为 nullable，确认按钮只在 `waiting_user_confirmation` 且后端返回凭证时可用。
- `frontend/src/App.test.tsx`：补充 active refund 优先级测试，防止 mount-time case snapshot 再次替换已恢复退款。
- `backend/tests/test_refund_request_execution.py`：补充高金额 agent 响应和 GET 聚合响应不暴露 `confirmation_hash` 的断言。

真实浏览器验收结果：
- 低金额：创建 `refund_req_-sfe6Ny_z8-VVHScT0sHPg` 后状态为 `waiting_user_confirmation`；刷新后页面仍显示同一 request，确认按钮可用，`localStorage` 只包含 `customer_agent.active_refund_request_id=refund_req_-sfe6Ny_z8-VVHScT0sHPg`；点击确认后变为 `succeeded`；再次刷新后仍显示 `succeeded`、`refund_record_id=refund_ayV9zWGk3wgA_B7w2JI2UA`、`idempotency_key=execute_refund:refund_req_-sfe6Ny_z8-VVHScT0sHPg`。
- 高金额：创建 `refund_req_Hfn8-VtEKvCqQ6kUuzOgfQ` 和 `approval_1dUbNZFfAHoEaJpLjoUjzQ` 后状态为 `waiting_approval`；刷新后 `GET /api/refunds/refund_req_Hfn8-VtEKvCqQ6kUuzOgfQ` 返回 `waiting_approval`、`approval_id=approval_1dUbNZFfAHoEaJpLjoUjzQ`、`confirmation_hash=null`；通过现有审批接口批准并执行后，再次刷新返回 `succeeded`、`refund_record_id=refund_9aCjObttQfG-DWGam9a8eA`、`idempotency_key=execute_refund:refund_req_Hfn8-VtEKvCqQ6kUuzOgfQ`、`confirmation_hash=null`。
- 刷新时捕获到的真实 GET 响应均来自 `/api/refunds/{refund_request_id}`，页面状态由该聚合响应重建；`localStorage` 实际只保存一个键值：`customer_agent.active_refund_request_id=<refund_request_id>`。

已执行验证：
```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_refund_request_execution.py tests/test_refunds_api.py tests/test_refund_persistence.py -q
Pop-Location
```
结果：`9 passed`，仅有既有 pytest cache 权限 warning。

```powershell
Push-Location frontend
pnpm exec tsc -b
Pop-Location
```
结果：通过。

```powershell
Push-Location frontend
pnpm test
pnpm build
Pop-Location
```
结果：当前沙箱普通权限下失败于 Vite/Rolldown 的 Windows `spawn EPERM`；提升权限请求被当前额度策略拒绝。上一轮同类命令在提升权限下通过，本轮未把这两项作为最终通过结论。

关键设计决策：
- 不复制退款业务规则到前端：前端只保存 active id、展示后端状态、调用受控确认 API。
- 不把 `confirmation_hash` 当成完整鉴权：它只是本地 Mock 阶段的确认内容绑定凭证。生产环境必须用真实 `user_id`、`tenant_id` 和订单归属校验替代当前 `conversation_id + 可读取确认凭证` 的方案，并由服务端会话或授权上下文恢复确认能力。
- 不新增 Redis、MQ、真实支付、取消退款或 request-level message 幂等；本轮只修刷新恢复和凭证暴露边界。

当前 git diff / 分支状态：
- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮修改：`frontend/src/App.tsx`、`frontend/src/App.css`、`frontend/src/api/client.ts`、`frontend/src/App.test.tsx`、`frontend/src/api/client.test.ts`、`backend/src/customer_agent/refunds/schemas.py`、`backend/src/customer_agent/refunds/service.py`、`backend/src/customer_agent/orchestrator/mock_agent.py`、`backend/tests/test_refund_request_execution.py`、`docs/project-status.md`。
- 工作区仍包含前序未提交改动和本地运行产物；本轮未回滚或删除这些既有内容。

状态自检：
- 状态一致：刷新后低金额 confirmed/succeeded 与高金额 waiting_approval/succeeded 都能以后端 GET 聚合响应恢复。
- 风险一致：仍未进入 Redis、MQ、真实支付、取消退款、request-level message 幂等或新页面开发。
- 下一步一致：唯一下一步是由用户确认是否继续做新的退款相关阶段；不要在本轮继续扩展业务范围。

阶段结束提醒：本轮工程阶段已结束，建议新开会话执行新的工程阶段。

## Case 会话状态与刷新恢复修复（2026-06-29）

本轮修复真实浏览器使用中暴露的两个状态问题：用户在输入框提交的真实问题没有进入 case snapshot，会被默认 mock 文案覆盖；页面刷新后默认回到队列第一个 case，并且高金额退款审批/执行后的状态容易丢失。

已完成内容：
- `backend/src/customer_agent/cases/service.py` 新增进程内 `_CASE_STATES`，用于在当前 mock 阶段记录每个 case 的真实用户消息、Agent 回复、系统状态和最后一轮 `AgentMessageResponse`。这让 `GET /api/cases/{case_id}` 不再每次重新生成默认会话和新审批单，而是优先返回已发生的真实会话状态。
- `backend/src/customer_agent/api/agent.py` 在 `/api/agent/message` 成功返回后调用 `record_case_agent_turn()`，把真实用户输入写入对应 case 的会话记录。这样前端发送特定订单退款问题后，刷新 case snapshot 仍能看到这条真实问题。
- `backend/src/customer_agent/cases/service.py` 在返回 snapshot 时会从 `approval_service` 刷新当前 `approval_status`。审批通过后再次拉取 case，不会退回 `approval_pending`，并会把 `tool_status` 更新为 `ready_to_execute`。
- `frontend/src/App.tsx` 新增 `customer_agent.selected_case_id` 本地保存与恢复。进入页面时优先打开上次选中的 case，而不是固定打开队列第一个 case。
- `frontend/src/App.test.tsx` 增加 selected case 恢复测试；`backend/tests/test_cases_api.py` 增加真实用户消息保留、刷新不重建审批单、审批后刷新状态同步三个测试。

这一步的作用：
- 对学习项目来说，它把“静态样例页面”推进到“真实用户输入驱动的会话状态”。虽然仍是 mock 数据，但用户输入、Agent 响应、审批状态已经开始形成可查询的 case 运行态。
- 对生产方向来说，它明确了下一层应该落到数据库的对象：case conversation/message state。当前 `_CASE_STATES` 是阶段性 mock 实现，解决刷新体验和工程链路，但后端进程重启后仍会丢失，不能当生产持久化。
- 对审计链路来说，它避免每次刷新生成新审批单，保持同一个 `approval_id`，否则 HITL 证据链会被刷新动作污染。

如何在前端验证：
1. 启动后端和前端。
2. 点击高金额 case `CASE-2406-002`，输入“我这个订单有问题，想退款。订单号是 ORD-20260623-0917。”并发送。
3. 刷新页面，应该仍停留在这个 case，而不是跳回第一个 case。
4. 多轮会话里应该保留刚才真实输入的问题，而不是只显示默认 mock 问题。
5. 对高金额退款走人工审批并继续执行后，再刷新页面，应继续打开该 case；审批状态不应重新变成新的 pending 审批单。

已执行验证：
```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest tests/test_cases_api.py
Pop-Location
```
结果：`6 passed`。有一个既有 pytest cache 写入 warning，不影响断言。

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest
Pop-Location
```
结果：`68 passed, 15 skipped`。有一个既有 pytest cache 写入 warning。

```powershell
Push-Location frontend
$env:CI='true'
pnpm test -- src/App.test.tsx
pnpm build
Pop-Location
```
结果：前端测试 `3 passed, 26 tests passed`，构建通过。普通沙箱下 Vitest/Vite 曾因 Windows `spawn EPERM` 失败，提升权限后通过。

当前遗留问题、风险和未完成项：
- `_CASE_STATES` 是进程内状态，不是数据库持久化；后端重启后 case 会话仍会回到 mock 初始状态。
- 真实生产方案需要新增 conversation/message 表或复用已有持久化层，把用户消息、Agent 消息、系统事件、trace/audit 关联写入 PostgreSQL。
- 当前只保存 selected case id 和 active refund request id 到浏览器本地；这解决刷新体验，但不是多设备、多客服、多租户的生产级会话恢复。
- 工作区仍包含大量前序未提交改动和本地运行产物，本轮未回滚、未删除这些既有内容。

当前 git diff / 分支状态：
- 当前分支：`codex/spec-ecommerce-agent`。
- 本轮核心修改：`backend/src/customer_agent/cases/service.py`、`backend/src/customer_agent/api/agent.py`、`backend/tests/test_cases_api.py`、`frontend/src/App.tsx`、`frontend/src/App.test.tsx`、`docs/project-status.md`。
- 注意：`frontend/src/App.tsx` 和 `frontend/src/App.test.tsx` 在本轮开始前已有较多前序改动；本轮只在其基础上增加 selected case 恢复逻辑和测试。

下一步唯一任务：
- 把 case 会话状态从进程内 `_CASE_STATES` 迁移到数据库持久化：设计 `conversations` / `conversation_messages` 或等价表结构，保存真实用户输入、Agent 回复、系统事件、关联 `trace_id` / `approval_id` / `refund_request_id`，并让 `GET /api/cases/{case_id}` 从持久化会话恢复。

## 基线整理与会话持久化开发前收束（2026-06-29）

本轮完成会话持久化开发前的基线整理。此前工作区包含多轮未提交的后端持久化、前端状态恢复、文档状态和本地运行产物；现在真实代码和文档已经按功能边界提交，本地数据库、日志、缓存、构建产物和虚拟环境只作为 ignored artifacts 保留。

已完成内容：
- 提交 `feat: add refund persistence baseline`：固定退款请求、退款记录、审批关联、受控执行幂等键、PostgreSQL readiness 和相关测试基线。
- 提交 `feat: restore case and refund UI state`：固定 case snapshot、真实用户输入记录、前端 selected case 恢复、退款状态刷新恢复和相关测试基线。
- 提交 `docs: record persistence baseline status`：固定 PostgreSQL 部署说明、阶段 8 策略计划、集成测试环境计划和状态文档。
- 清理 `docs/project-status.md` 末尾一段重复且不可读的旧 selected case 记录。
- 确认当前 `git status --short --ignored` 只剩 ignored 本地产物，没有未提交的真实代码或文档 diff。

本轮新增或整理过的关键提交：
- `41d68ac docs: add conversation persistence design`
- `6de05ec docs: add conversation persistence implementation plan`
- `6a6f1e8 chore: ignore local runtime artifacts`
- `a029768 feat: add refund persistence baseline`
- `cf2e076 feat: restore case and refund UI state`
- `d507543 docs: record persistence baseline status`

已执行验证：
```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest
Pop-Location
```
结果：`68 passed, 15 skipped, 1 warning`。warning 来自当前 Windows 沙箱下 pytest cache 目录权限，不影响断言结果。

```powershell
Push-Location frontend
$env:CI='true'
pnpm test -- src/App.test.tsx
pnpm build
Pop-Location
```
结果：前端测试 `3 passed, 27 tests passed`，构建通过。普通沙箱下 Vite/Vitest 曾触发 Windows `spawn EPERM`，提升权限后通过。

关键设计决策与原因：
- 先整理基线再进入会话持久化：避免把 `_CASE_STATES` 迁移、退款事实源、前端恢复状态和历史未提交 diff 混在同一个变更里，降低回归定位成本。
- 会话持久化只保存消息和引用：`conversations` / `conversation_messages` 不能复制退款、审批、执行或幂等状态作为真相，避免多个事实源互相打架。
- 本地运行产物只 ignore 不删除：数据库、日志、缓存、venv、node_modules 是开发环境产物，不属于提交内容，也不需要通过删除来制造“干净”假象。

当前遗留问题、风险和未完成项：
- `_CASE_STATES` 仍是进程内状态，后端重启后真实会话消息和最后一轮 Agent 可恢复状态仍会丢失。
- 左侧 mock case 队列、前端选中 case、面板 UI 状态暂不入库，仍按已确认约束留到后续阶段。
- 不保存模型内部推理、原始敏感工具结果、`confirmation_hash` 的约束还需要在会话持久化实现和测试中落地。

当前 git diff / 分支状态：
- 当前分支：`codex/spec-ecommerce-agent`。
- 当前真实工作区 diff：仅本节文档更新。
- ignored artifacts：`.tmp/`、`backend/customer_agent.db`、后端日志、`.venv/`、`node_modules/`、`frontend/dist/`、pytest cache 等本地运行产物。

下一步唯一任务：
- 基于 `docs/superpowers/plans/2026-06-29-conversation-persistence.md` 实现第一版会话消息持久化，目标是替换进程内 `_CASE_STATES` 的核心职责；不扩展退款、审批、真实支付、MQ、Redis 或前端新页面。

## Conversation Persistence 实现进展（2026-06-29）

本轮已在隔离 worktree `C:\Users\51322\Documents\客服agent\.worktrees\conversation-persistence` 和分支 `codex/conversation-persistence` 中完成会话消息持久化的主要后端实现。

已完成内容：
- 新增 `ConversationRecord` 和 `ConversationMessageRecord`，runtime schema bootstrap 会创建 `conversations` 与 `conversation_messages`。
- 新增 Alembic migration `20260629_0004_conversations.py`，让版本化迁移路径也能创建会话表。
- 新增 `ConversationRepository`，支持追加用户消息、Agent 面向用户回复、系统事件，并按 `sequence_no` 恢复多轮会话。
- 新增会话保存 sanitizer：`tool_results` 保存为空对象，`refund_request.confirmation_hash` 保存为 `null`，不持久化原始敏感工具结果和确认凭证。
- `record_case_agent_turn()` 已改为写入数据库；`build_case_snapshot()` 优先从数据库恢复真实用户输入和最后一轮 Agent 可恢复状态。
- 审批状态刷新仍以 `approval_requests` 为事实来源；会话表只保存 `approval_id` / `refund_request_id` 等引用。
- 默认 mock case 预览不会写入会话表，只有用户真实发送消息才会创建持久化会话。

已提交内容：
- `7a090d6 feat: add conversation persistence models`
- `1ee6530 feat: add conversation persistence migration`
- `9219311 feat: persist conversation turns`

尚未提交内容：
- `backend/src/customer_agent/cases/service.py`
- `backend/tests/test_cases_api.py`
- `docs/project-status.md`

未提交原因：
- 尝试提交 Task 4/5 时，Codex 提升权限请求被当前用量限制拒绝。没有绕过该限制继续执行 git commit。

已执行验证：
```powershell
Push-Location backend
$env:PYTHONPATH='src'
C:\Users\51322\Documents\客服agent\backend\.venv\Scripts\python.exe -m pytest tests/test_conversation_persistence.py tests/test_cases_api.py tests/test_persistence_database.py tests/test_migrations.py -q
Pop-Location
```
结果：`13 passed`。

```powershell
Push-Location backend
$env:PYTHONPATH='src'
C:\Users\51322\Documents\客服agent\backend\.venv\Scripts\python.exe -m pytest
Pop-Location
```
结果：`71 passed, 15 skipped, 1 warning`。warning 来自 pytest cache 写入权限，不影响业务断言。

```powershell
Push-Location frontend
$env:CI='true'
pnpm test -- src/App.test.tsx
Pop-Location
```
结果：普通沙箱下失败于 Vite/Rolldown 的 Windows `spawn EPERM`。本轮因 Codex 用量限制，未能提升权限重跑前端 smoke。

当前遗留问题和风险：
- Task 4/5 的 case service 改造已经通过测试，但尚未提交。
- 前端代码本轮未改动；前端 smoke 需要在权限允许后重跑确认。
- 会话持久化尚未做 message-level idempotency，重复提交同一用户消息仍可能产生重复轮次。
- 左侧 mock case 队列、前端 selected case、UI 面板状态仍不入库，符合当前阶段边界。

下一步唯一任务：
- 等提交权限恢复后，提交未提交 diff，重跑前端 smoke 和必要的后端验证，再做阶段收尾。不要在提交前扩展其他业务范围。
