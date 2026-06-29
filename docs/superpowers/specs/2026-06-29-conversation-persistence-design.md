# Conversation Persistence Design

## 背景

当前客服 Agent 已经具备订单查询、退款候选、HITL Approval、受控执行、审计和指标等基础能力。退款、审批、执行幂等、审计指标已经有数据库模型或 repository 边界，但 case 会话本身仍由 `backend/src/customer_agent/cases/service.py` 中的进程内 `_CASE_STATES` 保存。

这会导致两个核心问题：

- 后端进程重启后，真实用户输入、Agent 面向用户回复和最后一轮 Agent 状态会丢失。
- `GET /api/cases/{case_id}` 无法从持久化事实恢复会话，只能依赖进程内状态或重新生成 mock snapshot。

本阶段目标是替换 `_CASE_STATES` 的核心职责，把真实会话消息和最后一轮可恢复 Agent 状态落库。

## 目标

第一版只持久化真实会话消息和最后一轮 Agent 可恢复状态。

具体目标：

- 持久化用户真实输入。
- 持久化 Agent 面向用户的回复。
- 持久化必要系统事件，例如 intent/risk/tool_status 摘要。
- 持久化关联引用：`trace_id`、`approval_id`、`refund_request_id`。
- 支持后端进程重启后，`GET /api/cases/{case_id}` 恢复真实会话消息和最后一轮 Agent 状态。
- 用数据库 repository 替换 `_CASE_STATES` 的核心读写职责。

## 非目标

本阶段不做以下内容：

- 不把左侧 mock case 队列入库。
- 不保存前端选中 case。
- 不保存前端面板 UI 状态。
- 不复制退款、审批、执行、幂等的当前状态。
- 不保存模型内部推理。
- 不保存原始敏感工具结果。
- 不保存 `confirmation_hash`。
- 不引入 Redis、队列、真实支付、真实物流或真实用户账号体系。

## 第一性原则

### 1. 区分事实和引用

会话消息是事实：用户说了什么，Agent 对用户回复了什么，系统记录了什么摘要事件。

退款、审批、执行状态不是会话表的事实。会话表只能保存它们的引用：

- `approval_id`
- `refund_request_id`
- `trace_id`

查询当前审批状态时，仍以 `approval_requests` 为事实来源。查询当前退款状态时，仍以 `refund_requests`、`refund_records` 为事实来源。执行幂等仍以 `controlled_execution_keys` 为事实来源。

### 2. 持久化最小可恢复状态

`last_agent_response_json` 的用途是恢复最后一轮 Agent 可展示状态，而不是复制整个工具运行现场。

允许保存：

- `conversation_id`
- `trace_id`
- `reply`
- `intent`
- `risk`
- `amount`
- `order_id`
- `requires_approval`
- `approval_status` 的当时值
- `approval_id`
- `refund_request` 的非敏感摘要，且必须移除 `confirmation_hash`
- `tool_status`
- `audit_event`
- `trace_steps`
- `tool_calls` 的脱敏摘要

必须剔除或避免保存：

- `confirmation_hash`
- 原始敏感工具结果
- 可能包含 PII 的未经脱敏工具返回体
- 模型内部推理

### 3. 动态状态恢复时从事实来源刷新

`GET /api/cases/{case_id}` 从 `conversations` 读取最后一轮 Agent 状态后，需要刷新动态状态：

- 如果有 `approval_id`，从 `approval_requests` 刷新 `approval_status`。
- 如果关联退款申请，退款状态仍由 `/api/refunds/{refund_request_id}` 聚合返回；case snapshot 只保留引用和可展示摘要。

这样避免会话表中的旧状态覆盖真实业务状态。

## 数据模型

### `conversations`

用途：保存一个 case 对应的会话头和最后一轮可恢复 Agent 状态。

字段：

- `conversation_id`：主键。当前等于 case id，例如 `CASE-2406-002`。
- `case_id`：mock case id。当前和 `conversation_id` 相同，为未来真实 case 表预留边界。
- `last_trace_id`：最后一轮 Agent 的 trace id，可为空。
- `last_agent_response_json`：最后一轮脱敏后的 Agent 响应 JSON，可为空。
- `created_at`
- `updated_at`

约束：

- `conversation_id` 唯一。
- `case_id` 建索引。

### `conversation_messages`

用途：保存真实会话消息和系统摘要事件。

字段：

- `message_id`：主键。
- `conversation_id`：索引，关联 `conversations.conversation_id`。
- `sequence_no`：同一 conversation 内递增序号。
- `role`：`customer | agent | system`。
- `content`：消息内容。
- `trace_id`：可为空。
- `approval_id`：可为空。
- `refund_request_id`：可为空。
- `created_at`

约束：

- `(conversation_id, sequence_no)` 唯一。
- `conversation_id` 建索引。
- `trace_id`、`approval_id`、`refund_request_id` 建普通索引。

## Repository 接口

新增 `ConversationRepository`。

接口：

- `append_turn(conversation_id, case_id, customer_message, agent_response)`  
  追加三类消息：
  - customer：用户输入。
  - agent：Agent 面向用户回复。
  - system：`intent=... · risk=... · tool_status=...` 摘要。
  同时 upsert `conversations.last_agent_response_json`。

- `get_snapshot(conversation_id)`  
  返回：
  - conversation header
  - messages ordered by `sequence_no`
  - last agent response

- `clear()`  
  仅供测试使用。

实现要求：

- `append_turn` 必须在一个 DB session/transaction 内完成 header upsert、sequence 计算、messages insert 和 last response update。
- `sequence_no` 从当前最大值加 1。
- 保存 `last_agent_response_json` 前必须调用 sanitizer。

## Sanitizer

新增 `sanitize_agent_response_for_conversation(response)`。

职责：

- 输入 `AgentMessageResponse`。
- 输出可 JSON 序列化 dict。
- 移除 `refund_request.confirmation_hash`。
- 对 `tool_results` 默认不保存，或者保存为空对象。
- 保留 `tool_calls` 中已脱敏的 `args_masked` 和 `result_preview`。
- 保留 `trace_steps`、`audit_event`、`audit_events`，因为它们是面向审计/追踪的摘要，不是模型内部推理。

如果未来发现某个字段可能包含 PII，必须在 sanitizer 中集中处理，而不是在 repository 或 API 层分散处理。

## Case Snapshot 恢复流程

`GET /api/cases/{case_id}`：

1. 查 mock `_CASES`，确认 case 存在。
2. 查 `ConversationRepository.get_snapshot(case_id)`。
3. 如果存在会话：
   - 将 `conversation_messages` 映射为 `CaseMessage`。
   - 将 `last_agent_response_json` 还原为 `AgentMessageResponse`。
   - 用 `approval_service.get(approval_id)` 刷新 `approval_status` 和 `tool_status`。
   - 返回 `CaseSnapshotResponse`。
4. 如果不存在会话：
   - 不自动创建真实 conversation。
   - 可以返回空消息和 idle/read-only 状态，或继续保留当前 mock seed 行为用于选择 case 的演示。第一版推荐空消息，避免用户误以为已经发生真实咨询。

## 写入流程

`POST /api/agent/message`：

1. 执行现有 `simulate_agent_message(payload)`。
2. 记录 observability。
3. 如果 `payload.conversation_id` 对应已知 case：
   - 调用 `ConversationRepository.append_turn(...)`。
4. 返回 Agent 响应。

这保持 Agent 编排逻辑不依赖数据库细节，数据库写入集中在 case/conversation 边界。

## 迁移策略

新增 Alembic migration：

- 创建 `conversations`。
- 创建 `conversation_messages`。
- 添加必要索引和唯一约束。

SQLite 本地 bootstrap：

- `Base.metadata.create_all()` 会创建新表。
- 不需要为新表写 `ALTER TABLE` 兼容逻辑，因为旧库没有这两张表时可以直接 create。

PostgreSQL：

- 必须通过 Alembic migration 管理 schema。
- `ensure_database_schema_ready()` 继续以 Alembic head 为生产 schema gate。

## 测试计划

### Repository 测试

覆盖：

- append 一轮后能读回 customer/agent/system 三条消息。
- append 两轮后 `sequence_no` 递增，消息顺序稳定。
- `last_agent_response_json` 可恢复为 `AgentMessageResponse`。
- `confirmation_hash` 不会写入 `last_agent_response_json`。

### API/Service 测试

覆盖：

- `POST /api/agent/message` 后，`GET /api/cases/{case_id}` 返回真实用户输入。
- 使用同一个 SQLite 文件创建第二个 app/session 后，仍能恢复真实用户输入和最后一轮 Agent 状态。
- 审批通过后，`GET /api/cases/{case_id}` 从 `approval_requests` 刷新 `approval_status=approval_approved`，而不是使用旧 JSON 中的 pending。

### Regression 测试

覆盖：

- 不应重新生成新的 `approval_id`。
- 不应保存 `confirmation_hash`。
- 不应保存原始敏感工具结果。

## 风险与后续

### 当前风险

- 第一版仍依赖 mock case 队列；真实 case 生命周期未入库。
- `last_agent_response_json` 是恢复快照，不是长期事件溯源模型。长期更完整的方案应从消息、工具调用、审计事件重建状态。
- 当前没有多租户隔离字段，例如 `tenant_id`、`customer_id` 授权边界。未来接入真实账号体系时必须补。

### 后续方向

- 将 mock case 队列迁移为真实 `cases` 表。
- 为 conversation 增加 `tenant_id`、`customer_id`、`assigned_agent_id`。
- 引入 message-level idempotency，避免同一用户消息重复提交创建多轮重复消息。
- 把 RAG citation、memory write decision 等进一步拆成专用事实表。

## 自检结论

- 本设计只持久化真实会话消息和最后一轮可恢复 Agent 状态。
- 本设计没有把退款、审批、执行、幂等状态复制为会话表真相。
- 本设计不保存 `confirmation_hash`、模型内部推理、原始敏感工具结果或前端 UI 状态。
- 本设计可以用现有 SQLAlchemy、Alembic、SQLite/PostgreSQL 兼容路径实现，不引入新基础设施。
