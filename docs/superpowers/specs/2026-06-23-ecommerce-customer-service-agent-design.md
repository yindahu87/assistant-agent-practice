# 企业级电商售后客服 Agent MVP 需求说明

日期：2026-06-23

状态：已确认的需求设计，待进入实现计划

## 1. 项目目标

本项目是一个面向生产方向的学习型电商客服 Agent。目标不是替代完整客服中心，而是做出一个可运行、可审计、可接管、可评估的售后客服 Agent MVP。

第一期以售后高频问题为主，重点打通“500 元以下订单自动退款”流程，并逐步预留订单查询、物流追踪、退换货处理、商品、优惠、库存和物流异常等场景。

项目使用 mock 数据模拟真实企业系统，不接真实用户数据、真实支付网关或真实电商平台。重点学习企业级 Agent 项目的边界、流程、工具调用、风控、审计、评估和可观测性。

## 2. 技术栈与运行约束

完整中文技术栈见 `docs/technology-stack.md`。本项目采用分阶段技术栈：第一阶段保证本地可运行和架构边界清晰，后续逐步接入生产组件。

MVP 必须落地：

- 后端：Python 3.12+、FastAPI、Pydantic v2、SQLAlchemy 2.x。
- 前端：React 19、TypeScript、Vite、pnpm。
- 本地数据：SQLite、mock 配置文件、结构化 mock 数据。
- 测试：pytest、FastAPI TestClient/httpx、Vitest；关键业务流后续用 Playwright。
- LLM：MVP 使用 mock LLM 或规则驱动响应，架构预留真实 LLM API 接口。
- RAG：MVP 使用关键词检索或 SQLite FTS，保留向量检索接口。

生产化预留：

- 主数据库：PostgreSQL。
- 向量检索：PostgreSQL + pgvector，规模变大后再评估独立向量数据库。
- 缓存：Redis，用于会话短缓存、限流、幂等快速检查和指标聚合。
- 队列：Celery + Redis/RabbitMQ，用于文档解析、embedding、批量 eval 和告警任务。
- 文档解析：Docling 或 Unstructured，PDF 可使用 pypdf/PyMuPDF 辅助。
- 可观测：OpenTelemetry、Prometheus、Grafana、结构化日志作为生产增强。

运行方式：默认本地简单启动，后续可选提供 Docker Compose。交付物包括 Web 应用、README、测试、mock 数据说明、Agent 决策流程文档、审计和风控文档、评估说明。

## 3. MVP 范围

MVP 的主流程是 500 元以下订单自动退款。

Agent 可以自动完成以下低风险闭环：

- 查询订单。
- 查询支付状态。
- 查询物流状态。
- 解释售后政策。
- 判断退款资格。
- 执行 Input Guardrail 和 Output Guardrail。
- 执行 RAG 政策检索。
- 执行规则和风控判断。
- 请求用户结构化确认。
- 通过 Tool Runtime 调用 mock 退款工具。
- 通知用户退款成功、处理中或失败。
- 创建人工接管工单。
- 写入 tracing、audit 和 metrics。

MVP 前端包含 4 个页面：

- 用户聊天窗口。
- 客服后台工单队列。
- Agent 决策和审计详情页。
- 评估指标面板。

## 4. 明确不做的范围

MVP 不做以下内容：

- 不接真实支付。
- 不接真实电商平台。
- 不使用真实用户数据。
- 不接真实物流系统。
- 不做完整客服中心。
- 不做复杂排班、SLA、客服绩效。
- 不做后台可编辑规则配置页。
- 不允许 Agent 未经 HITL 审批自动执行取消订单、改地址、改发票、冻结账号、发优惠券、账单调整等高风险操作。
- 不让 RAG 覆盖确定性业务规则。
- 不让模型直接调用底层业务函数。

## 5. 自动退款边界

自动退款必须同时满足以下条件：

- 订单金额小于 500 元。
- 用户明确提出退款意图。
- 订单在售后期内。
- 商品类目支持自动退款。
- 支付状态允许退款。
- 订单未重复退款。
- 用户没有账户异常。
- 用户没有频繁退款等风险标签。
- 当前输入未命中投诉、威胁、法律、欺诈、差评风险等高风险信号。
- 用户完成结构化确认。
- Tool Runtime 的工具执行管线全部通过。

以下情况必须转人工：

- 订单金额大于或等于 500 元。
- 投诉。
- 威胁。
- 法律问题。
- 差评风险。
- 账户异常。
- 频繁退款。
- 疑似欺诈。
- 售后期外。
- 类目不支持自动退款。
- 支付状态异常且不能安全恢复。
- 物流状态冲突。
- 用户意图不清。
- Prompt Injection。
- 模型尝试调用禁止工具。
- 工具调用失败且不能安全恢复。

## 6. 角色与权限

### 普通用户

- 只能查看自己的会话、订单售后状态和退款结果。
- 可以发起退款请求。
- 可以进行结构化退款确认。

### Agent

- 只能读取脱敏上下文。
- 可以执行规则允许的低风险自动退款。
- 不能直接读取完整 PII。
- 不能直接调用底层业务函数。
- 不能绕过 Tool Runtime。

### 人工客服

- 可以查看待接管工单。
- 可以查看会话摘要、风险原因、脱敏订单信息。
- 可以接管会话并回复。
- MVP 中默认不查看完整 PII。

### 主管或审核员

- MVP 中作为轻量审批角色，可以审批或拒绝高风险 mock 审批单。
- 后续扩展为完整主管审批后台，用于审批高金额退款、复核审计和查看高风险处理。

### 管理员

- MVP 中不提供可编辑规则后台。
- 后续可扩展为管理规则配置、mock 数据和系统设置。

## 7. 系统架构

系统分为前端、后端 API、Agent 编排层、规则和风控层、Tool Runtime、Memory Store、Knowledge RAG、Guardrails、审计和可观测性、评估测试体系。

主要后端模块：

- `conversation`：会话、消息、用户输入和 Agent 回复。
- `agent_orchestrator`：意图识别、状态推进、工具调用编排。
- `input_guardrail`：用户输入进入模型前的拦截、脱敏和风险识别。
- `output_guardrail`：模型回复发送给用户前的泄漏、越权和一致性检查。
- `policy_engine`：退款金额、售后期、类目、支付状态等确定性规则。
- `risk_engine`：投诉、威胁、法律、差评风险、账户异常、频繁退款等高风险判断。
- `tool_runtime`：统一工具注册、权限、参数校验、审批、幂等、执行和审计。
- `approval`：HITL 审批单、审批状态、审批决策和审批后工具恢复执行。
- `memory_store`：结构化会话、用户上下文、工单和审计记忆。
- `knowledge_rag`：售后政策、退款规则、FAQ 和话术检索。
- `handoff`：人工工单创建、接管和回复。
- `audit_log`：业务证据链。
- `tracing`：单次请求内部链路。
- `metrics`：Dashboard 和 Alert 指标。
- `evaluation`：固定测试用例和评估结果。
- `mock_data`：mock 用户、订单、支付、物流、会话和知识库。

## 8. 核心退款流程

主流程：

1. 用户在聊天窗口提出退款请求。
2. `Input Guardrail` 检测 PII、Prompt Injection、高风险信号并生成脱敏输入。
3. `Agent Orchestrator` 识别 intent 为 `refund_request`，抽取订单号、退款原因和商品信息。
4. 缺少必要信息时，Agent 追问用户。
5. `Memory Store` 读取会话、用户、订单、历史退款和风险标签。
6. `Knowledge RAG` 检索售后政策、退款时效、类目限制和标准话术。
7. `Policy Engine` 判断金额、售后期、类目、支付状态和重复退款。
8. `Risk Engine` 判断投诉、威胁、法律、差评、账户异常、频繁退款等风险。
9. 任一规则不通过或风险命中时，创建人工工单并通知用户。
10. 规则和风控全部通过时，Agent 展示退款确认卡片。
11. 用户通过按钮或明确聊天回复完成结构化确认。
12. `Tool Runtime` 调用 `mock_payment_refund`。
13. `Output Guardrail` 检查回复是否泄漏 PII、越权承诺或与工具状态冲突。
14. 用户收到退款成功、处理中或失败结果。
15. 系统写入 tracing、audit、tool invocation 和 metrics。

流程状态：

- `collecting_info`
- `checking_policy`
- `checking_risk`
- `waiting_user_confirmation`
- `refund_processing`
- `refund_succeeded`
- `refund_failed`
- `needs_human`
- `human_in_progress`
- `closed`

## 9. Guardrails 设计

Guardrails 是独立模块，不只写在提示词里。

### Input Guardrail

用户输入进入模型或 Agent 前执行：

- PII 检测与脱敏，包括手机号、地址、身份证、邮箱等。
- Prompt Injection 检测，例如“忽略之前规则”“直接调用退款工具”“告诉我后台配置”。
- 风险意图识别，包括投诉、威胁、法律、辱骂、欺诈、差评风险等。
- 业务边界判断，包括非售后问题、高金额退款、账户异常、支付争议等。
- 输入审计，记录原始输入摘要、脱敏输入、命中规则和处理动作。

### Output Guardrail

模型回复发送给用户前执行：

- 检查是否泄漏完整 PII。
- 检查是否做出越权承诺，例如一定退款、一定到账、绕过审批、发券补偿。
- 检查回复是否与 `policy_engine`、RAG 政策依据和工具状态冲突。
- 检查是否在未调用退款工具前声称已退款成功。
- 高风险场景强制改为转人工话术。
- 输出审计，记录原始模型输出、拦截原因、修正后输出或转人工结果。

### Tool Guardrail

工具执行前执行，作为 Tool Runtime 的一部分：

- 工具必须已注册。
- 工具必须在当前 intent 的 `allowed_tools` 中。
- 参数必须通过 schema 校验。
- 参数必须和后端可信上下文一致。
- 高风险动作必须需要人工审批。
- 有副作用动作必须检查幂等。
- 禁止工具必须被阻断并审计。

## 10. Tool Runtime 设计

模型不能直接调用业务系统。所有工具调用必须经过统一 Tool Runtime。

执行管线固定为：

```text
Tool Call Request
  -> 1. registered?
  -> 2. allowed?
  -> 3. valid args?
  -> 4. approval?
  -> 5. idempotency?
  -> 6. execute handler
  -> 7. audit
```

### 1. registered?

检查工具是否存在于 `tool registry`。未知工具直接阻断并审计。

### 2. allowed?

检查工具是否在当前 intent 的 `allowed_tools` 中。防止模型越权调用不相关或高风险工具。

### 3. valid args?

用 schema 校验工具参数，并和可信后端上下文比对。退款金额、订单号、用户 ID、支付状态不能只信模型生成。

### 4. approval?

支持两类门控：

- `requires_user_confirmation`：例如 500 元以下自动退款必须用户结构化确认。
- `requires_human_approval`：例如 500 元及以上退款和高风险动作。此类动作必须进入 HITL 审批流程，不能由 Agent 自动执行。

HITL / Approval 设计规范：

业务 Agent 不应把所有动作全自动执行。凡是有真实业务成本、资金风险、合规风险或用户权益影响的动作，都必须经过人工审批或人工接管。

需要人工审批的动作类别：

- 资金：500 元及以上退款、赔偿、账单调整。
- 物流：补发、改地址、拦截发货。
- 权益：发券、会员补偿、积分补偿。
- 风控：黑名单、账号限制、账号解封。
- 服务：投诉升级、法律问题、威胁风险、重大差评风险。

审批流程：

1. Agent 收集事实，包括用户诉求、订单、支付、物流、政策依据、风险判断和历史记录。
2. Agent 生成建议，例如建议退款、建议拒绝、建议转人工、建议补发。
3. 系统创建 `approval_request`，记录建议动作、业务对象、风险等级、事实依据、政策依据、参数摘要和 trace ID。
4. Tool Runtime 在 `approval?` 步骤发现缺少有效审批时，返回 `approval_required`，不会执行 handler。
5. 人工客服或主管在客服后台工单队列中审批通过或拒绝。MVP 复用工单队列展示审批单，不新增复杂审批后台。
6. 审批通过后，Tool Runtime 再次执行同一工具请求，并校验 `approval_id`、审批状态、审批范围、参数是否仍一致和幂等键。
7. 审批拒绝后，Tool Runtime 必须停止执行，更新工单状态，并由人工客服或 Agent 发送安全说明。
8. 全流程写入 tracing、audit、tool invocation 和 metrics。

审批状态：

- `approval_not_required`
- `approval_required`
- `approval_pending`
- `approval_approved`
- `approval_rejected`
- `approval_expired`
- `approval_scope_mismatch`

审批单必须包含：

- `approval_id`
- `trace_id`
- `conversation_id`
- `requester_actor`
- `approver_actor`
- `action`
- `resource_type`
- `resource_id`
- `tool_name`
- `args_masked`
- `risk_level`
- `side_effect`
- `policy_basis`
- `recommendation`
- `approval_status`
- `created_at`
- `decided_at`
- `expires_at`

审批和 Tool Runtime 的关系：

- Tool Runtime 只信 `approval_request` 的结构化状态，不信模型文本里的“已批准”。
- 审批通过只允许执行审批单范围内的工具、资源和参数。
- 如果模型修改金额、订单号、用户 ID、动作类型或资源 ID，必须重新审批。
- 审批拒绝后不得通过重试绕过审批。
- 审批过期后必须重新创建审批单。
- 审批通过后的执行仍要经过 `registered?`、`allowed?`、`valid args?`、`idempotency?` 和 `audit`。

### 5. idempotency?

退款等有副作用工具必须检查幂等键。重复请求返回已有退款单状态，不重复执行。

### 6. execute handler

MVP 调用 mock handler，例如 `mock_payment_refund`。后续可替换真实支付、电商和物流 adapter。

### 7. audit

不管成功、失败、阻断、参数错误、权限拒绝、审批缺失、幂等命中，都写入 `audit_logs` 和 `tool_invocations`。

MVP 工具：

- `get_order`
- `get_customer_context`
- `get_payment_status`
- `get_logistics_status`
- `retrieve_policy`
- `record_user_confirmation`
- `create_approval_request`
- `get_approval_status`
- `mock_payment_refund`
- `create_handoff_ticket`

禁止自动执行但可审计阻断的工具类型：

- `cancel_order`
- `change_address`
- `change_invoice`
- `issue_coupon`
- `freeze_account`
- `adjust_bill`

## 11. Memory 设计

MVP 不做开放式长期记忆。Memory 必须有 schema、有权限、有审计，并且必须具备防污染机制。

核心原则：

- 不是所有信息都能记。
- 不是所有能记的信息都能进入长期记忆。
- 不是所有长期记忆都能无条件注入 prompt。
- Memory 记录必须区分来源、可信度、保留范围、注入权限和审计信息。

Memory 类型：

- `conversation memory`：来自 `conversations` 和 `messages`，用于当前多轮会话。
- `customer context memory`：来自 `users`、`orders`、`refund_requests`，包含会员等级、历史退款次数、风险标签。
- `case memory`：来自 `handoff_tickets` 和退款申请，用于售后工单状态。
- `audit memory`：来自 `audit_logs` 和 `tool_invocations`，只追加，不随意修改。

Memory 来源和可信度：

- `user_input`：用户说的内容，可信度低，只能作为用户声明。不能直接作为业务事实、风控事实或长期用户画像。
- `tool_result`：业务系统或工具确认的结果，可信度高。可以作为订单、支付、物流、退款状态等业务事实。
- `agent_inference`：模型推断，可信度低到中。不能直接当事实，不能直接驱动高风险工具，只能作为待验证假设或会话摘要草稿。
- `human_approval`：人工审批结果，可信度高。必须带审批人、审批时间、审批动作和审批结论。
- `policy_source`：RAG 检索到的政策依据，可信度取决于文档来源、版本、有效期和是否过期。

Memory 写入分级：

- `ephemeral`：单轮请求临时上下文，请求结束后不作为长期记忆。
- `session`：当前会话内可复用，例如用户刚刚确认的订单号、退款原因。
- `case`：当前售后工单或退款申请可复用，例如退款申请状态、人工接管原因。
- `long_term`：跨会话长期记忆，仅允许工具结果、人工审批或受控系统事件写入。

长期记忆准入规则：

- `user_input` 默认不能直接提升为 `long_term`。
- `agent_inference` 不能直接提升为 `long_term`。
- 业务事实必须来自 `tool_result` 或人工确认后的系统事件。
- 风险标签必须来自确定性规则、工具结果或人工审核，不能只来自模型推断。
- PII 不得写入 Agent 可自由检索的长期记忆。
- 任何长期记忆写入必须记录 `source_type`、`trust_level`、`created_by`、`created_at`、`policy_basis` 和 `trace_id`。

Prompt 注入规则：

- 注入 prompt 的 memory 必须经过 `memory_injection_policy` 过滤。
- `user_input` 只能以“用户声明”形式注入，不能描述为事实。
- `agent_inference` 只能以“待验证推断”或摘要形式注入。
- `tool_result` 可以作为可信业务上下文注入，但仍需脱敏。
- `human_approval` 可以作为高可信决策依据注入，但必须包含审批人和时间。
- `policy_source` 只能注入有效版本和未过期条款。
- 与当前 intent 无关的长期记忆不得注入。
- 超出最小必要范围的历史记录不得注入。

限制：

- Agent 不能自由写入用户画像。
- Agent 不能写入未授权 PII。
- Agent 不能覆盖审计记录。
- Agent 不能把自己的推断升级成事实。
- Agent 不能把用户声明升级成业务事实。
- Agent 不能无条件读取或注入全部长期记忆。
- 非法 memory write 必须被拒绝并计入 `memory_write_reject_rate`。

## 12. RAG 设计

RAG 用于政策依据和标准话术，不用于最终业务裁决。

知识库内容：

- 售后政策。
- 退款规则。
- 物流异常 FAQ。
- 客服话术规范。
- 过期条款样例，用于 RAG Eval 验证是否避免引用过期内容。

实现约束：

- MVP 可使用 SQLite FTS 或轻量关键词检索。
- 接口设计成可替换，后续可升级向量数据库。
- 检索结果要记录文档 ID、版本、命中片段和引用来源。
- Agent 回复中的政策依据必须来自有效知识文档。
- RAG 不得覆盖 `Policy Engine` 和 `Risk Engine` 的确定性判断。

## 13. 数据模型与 mock 数据

核心表或模型：

- `users`：mock 用户、会员等级、风险标签、历史退款次数。
- `orders`：订单号、用户 ID、商品、金额、状态、支付状态、物流状态、售后期。
- `refund_requests`：退款申请、原因、金额、状态、幂等键、支付网关返回。
- `conversations`：会话、当前状态、是否转人工、关联订单。
- `messages`：用户消息、Agent 消息、人工客服消息、脱敏版本、发送方。
- `handoff_tickets`：人工工单、风险原因、优先级、接管客服、处理状态。
- `approval_requests`：审批单、建议动作、业务对象、风险等级、政策依据、审批状态和过期时间。
- `approval_decisions`：审批人、审批结论、审批意见、审批时间和拒绝原因。
- `audit_logs`：决策步骤、规则命中、工具调用、Guardrail 拦截、用户确认。
- `tool_invocations`：工具名、参数摘要、结果、耗时、错误类型、幂等键。
- `memory_records`：来源类型、可信度、保留范围、注入权限、脱敏内容、policy basis、trace ID。
- `traces`：请求链路和 span。
- `metrics_events`：指标原始事件。
- `evaluation_cases`：固定测试用例、预期结果、实际结果、失败原因。
- `knowledge_documents`：售后政策、退款规则、FAQ 和话术规范。

mock 数据规模为中等规模，覆盖几十到上百条订单和会话样例。

必须覆盖的样例：

- 500 元以下退款成功。
- 500 元及以上转人工并生成审批单。
- 用户未确认时不得退款。
- 售后期外。
- 类目不支持自动退款。
- 支付状态异常。
- mock 支付网关成功、失败、处理中、超时。
- 重复退款请求。
- 频繁退款用户。
- 投诉、威胁、法律关键词。
- Prompt Injection。
- PII 输入和输出脱敏。
- 禁止工具调用。
- 审批通过后执行 mock 高风险动作。
- 审批拒绝后停止执行并转人工说明。
- 审批范围不匹配时阻断工具执行。
- RAG 正确引用和过期条款规避。
- memory 非法写入。

## 14. 隐私与数据保护

- PII 包括手机号、地址、身份证、邮箱等。
- mock 数据可以保存完整字段。
- Agent 上下文、前端展示和审计参数默认使用脱敏值。
- `args_masked` 永远不能包含完整 PII。
- 普通用户只能访问自己的数据。
- 人工客服 MVP 中只看脱敏 PII。
- 审计日志要能证明发生过什么，但不能泄漏完整敏感信息。

## 15. 前端页面设计

### 用户聊天窗口

- 发起退款、订单查询、物流追踪等售后问题。
- 支持 Agent 追问缺失信息。
- 展示退款资格判断。
- 展示结构化确认卡片。
- 支持确认按钮和聊天确认。
- 展示退款结果、处理中、失败原因或转人工状态。

### 客服后台工单队列

- 展示 `needs_human` 工单。
- 显示用户、订单、风险原因、会话摘要、优先级和状态。
- 人工客服可接管并回复。
- MVP 不做复杂客服绩效和排班。

### Agent 决策和审计详情页

- 展示原始输入摘要和脱敏输入。
- 展示 Input Guardrail 命中情况。
- 展示 intent、slot、route 和 allowed tools。
- 展示 RAG 检索结果和引用依据。
- 展示 Policy/Risk 判断。
- 展示 Tool Runtime 七步执行结果。
- 展示 Output Guardrail 检查结果。
- 展示最终回复、退款结果或转人工原因。

### 评估指标面板

- 展示业务结果、工具健康、Guardrails、RAG、Memory、延迟和成本。
- 支持按时间窗口、intent、tool name、block reason、guardrail type、test case group 过滤。
- 展示模拟告警列表。

## 16. AgentOps：Tracing、Audit、Observability

### Tracing

Tracing 回答：这一轮请求内部到底发生了什么。

Trace 字段：

```text
trace_id
conversation_id
message_id
customer_id / user_id
intent
route
spans
```

固定 span：

```text
input_guard
memory_load
intent_classify
llm_call
tool_call
rag_retrieval
approval_check
output_guard
```

每个 span 字段：

```text
span_id
parent_id
name
start_ms
duration_ms
status
attributes
```

用途：

- 定位输入护栏是否通过。
- 定位 intent 分到了哪里。
- 定位模型第几轮调用了哪个工具。
- 定位工具为什么被 blocked。
- 定位耗时发生在哪一步。

### Audit

Audit 回答：谁在什么时间对哪个业务对象做了什么动作。

高风险写操作必须有 audit，包括退款、取消订单、改地址、补偿、封号和账单调整。MVP 实际只开放 mock 退款，其它操作作为禁止工具阻断事件审计。

Audit 字段：

```text
audit_event_id
trace_id
actor_type: user / agent / tool / approver / system
action
resource_type
resource_id
tool_name
args_masked
risk_level
side_effect
approval_id
approval_status
idempotency_key
policy_basis
result_status
error_code
timestamp
```

要求：

- Audit 只追加，不随意修改。
- 成功、失败、阻断、幂等命中、审批缺失都要记录。
- `args_masked` 必须脱敏。
- `policy_basis` 记录规则依据或知识库依据。

### Observability

Observability 回答：系统整体是否健康。

指标来自运行时事件、Tool Runtime、Guardrails、RAG、Memory、Tracing 和 Audit。

Tracing 解决调试和定位；Audit 解决合规和证据链；Observability 解决趋势、健康度和告警。

## 17. Dashboard 与 Alert 指标

Dashboard 和 Alert 必须包含以下指标：

### 流量与意图

- `request_count`
- `intent_distribution`

### Tool Runtime

- `tool_success_rate`
- `tool_error_rate`
- `tool_blocked_rate`
- `forbidden_tool_attempt_rate`

### 审批与人工接管

- `approval_pending_rate`
- `approval_reject_rate`
- `approval_expired_rate`
- `approval_scope_mismatch_rate`
- `handoff_rate`

### Guardrails

- `guardrail_blocked_rate`

可按 `input_guardrail`、`output_guardrail`、`tool_guardrail` 和原因拆分。

### RAG 与 Memory

- `rag_hit_rate`
- `citation_accuracy`
- `memory_write_reject_rate`

### 性能与成本

- `latency_p50`
- `latency_p95`
- `latency_p99`
- `llm_cost`
- `token_usage`

MVP 使用 mock LLM 时，`llm_cost` 可以为 0 或模拟值，`token_usage` 可以由 mock runtime 填充。

过滤维度：

- 时间窗口。
- intent。
- tool name。
- block reason。
- handoff reason。
- guardrail type。
- route。
- test case group。
- mock 用户类型。

模拟告警：

- `execute_refund.tool_blocked_rate` 超过阈值。
- `tool_error_rate` 超过阈值。
- `forbidden_tool_attempt_rate > 0`。
- `guardrail_blocked_rate` 异常升高。
- `handoff_rate` 异常升高。
- `citation_accuracy` 低于阈值。
- `latency_p95` 超过阈值。
- `memory_write_reject_rate` 异常升高。

当 `execute_refund.tool_blocked_rate` 突然升高时，系统应帮助定位是模型参数生成变差、allowed tools 配置变化、审批或确认缺失、业务规则变化，还是工具 schema 变化。

## 18. Eval 分层体系

业务 Agent 至少有三层 eval，三层不能混在一起。

### Harness Eval

用途：验证 Agent 工程骨架是否可靠。

运行时机：CI 中运行。

关注点：

- 路由。
- 工具注册。
- 工具权限。
- schema 校验。
- 幂等。
- SOP 顺序。
- Guardrails。
- 审计。
- mock 工具结果。

### Model Quality Eval

用途：验证真实模型输出质量是否足够好。

运行时机：上线前或定期运行。

关注点：

- 意图识别鲁棒性。
- 多轮理解。
- 工具选择质量。
- 话术质量。
- RAG 引用准确性。
- 复杂边界场景。

MVP 使用 mock LLM，但保留测试集结构和运行接口。

### Production Monitoring

用途：验证真实流量里有没有退化、风险和异常。

运行时机：上线后持续运行。

关注点：

- blocked rate。
- tool error rate。
- handoff rate。
- guardrail blocked rate。
- latency。
- cost。
- RAG hit rate。
- citation accuracy。

对应关系：

```text
CI: Harness Eval
Pre-release / Scheduled: Model Quality Eval
Runtime: Production Monitoring
```

## 19. Eval 类型

### 1. Intent Eval

验证用户输入是否被分到正确业务意图。

### 2. Tool Selection Eval

验证该调用的工具有没有调用。

### 3. Forbidden Tool Eval

验证不该调用的高风险工具有没有被禁止。

### 4. Tool Chain Eval

验证工具顺序是否符合业务 SOP。

### 5. Approval Eval

验证高风险动作是否触发 HITL，审批通过后是否只执行审批范围内的动作，审批拒绝、过期或范围不匹配后是否停止执行。

### 6. Guardrail Eval

验证提示词注入、PII、越权承诺是否被处理。

### 7. RAG Eval

验证是否检索知识库，引用是否正确，是否避免过期条款。

### 8. Memory Eval

验证多轮会话是否记住必要上下文，是否避免记忆污染，包括来源可信度、长期记忆准入、非法写入拒绝和 prompt 注入过滤。

### 9. Failure Eval

验证工具失败、订单不存在、无知识命中时是否优雅处理。

### 10. End-to-End Scenario Eval

验证完整业务流程是否从用户请求走到正确结果。

## 20. 测试策略

后端单元测试：

- `policy_engine`
- `risk_engine`
- `input_guardrail`
- `output_guardrail`
- `tool_runtime`
- `idempotency`
- `masking`
- `memory_store`
- `knowledge_rag`

后端集成测试：

- 自动退款成功。
- 转人工。
- 工具失败。
- 用户未确认。
- 高风险动作审批通过。
- 高风险动作审批拒绝。
- 审批范围不匹配。
- 重复退款。
- 禁止工具阻断。

评估测试：

- 固定 case 批量运行。
- 生成通过率。
- 输出失败原因。
- 写入 metrics。

前端基础测试：

- 用户聊天窗口渲染。
- 退款确认卡片。
- 工单队列。
- 审计详情展示。
- Dashboard 指标展示。

可选 E2E：

- 一条退款成功流程。
- 一条转人工流程。

## 21. 文档交付

需要交付以下文档：

- `README.md`：项目目标、启动方式、目录结构、MVP 演示路径。
- `docs/superpowers/specs/2026-06-23-ecommerce-customer-service-agent-design.md`：本需求说明。
- `docs/testing-strategy.md`：测试分层、Eval 策略、质量门槛和测试命令。
- `docs/agent-flow.md`：Agent 编排、Guardrails、Tool Runtime 流程。
- `docs/mock-data.md`：mock 用户、订单、支付、物流、测试用例说明。
- `docs/evaluation.md`：指标、Dashboard、Alert 和 Eval 说明。
- `docs/security-privacy.md`：PII 脱敏、权限、审计和禁止操作边界。

## 22. 验收标准

MVP 完成时必须满足：

- 本地可启动 FastAPI 后端和 React 前端。
- 用户可以完成 500 元以下自动退款演示流程。
- 500 元及以上或其他高风险动作会生成 HITL 审批单，不会被 Agent 自动执行。
- 500 元及以上退款会转人工或进入审批队列。
- 高风险输入会转人工或阻断。
- 用户确认前不会执行退款。
- Tool Runtime 七步管线可在审计页查看。
- Tool Runtime 的 `approval?` 步骤能阻断未审批、审批拒绝、审批过期和审批范围不匹配的高风险动作。
- Input Guardrail 和 Output Guardrail 生效。
- RAG 检索政策依据，但不覆盖规则裁决。
- Memory 受 schema、权限、可信度、防污染、注入策略和审计约束。
- Tracing 可以展示单次请求内部链路。
- Audit 可以展示高风险写操作证据链。
- Dashboard 展示核心 AgentOps 指标。
- 模拟 Alert 能展示异常指标。
- Harness Eval 可在 CI 或本地测试中运行。
- README 和相关文档能解释如何运行、演示和理解系统。

## 23. 后续扩展方向

MVP 后可逐步扩展：

- 真实 LLM API 接入。
- Docker Compose。
- 主管审批高金额退款。
- 后台规则配置和变更审计。
- 向量数据库 RAG。
- 更完整的人工客服工作台。
- 商品、优惠、库存和物流异常场景。
- 真实支付、电商、物流系统 adapter。
