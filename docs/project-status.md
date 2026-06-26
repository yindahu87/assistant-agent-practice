# 项目状态

更新时间：2026-06-26

## 当前阶段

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

## 当前本地启动状态

最近一次检查：`127.0.0.1:5173` 和 `127.0.0.1:8000` 都没有监听进程。

结论：当前网站打不开不是单纯后端没启动，而是前端 dev server 也没有启动。完整交互需要同时启动：

- 前端：`http://127.0.0.1:5173`
- 后端：`http://127.0.0.1:8000`

## 下一步

阶段 7 Task 4 Documentation and Status Closeout 已完成。下一步唯一任务：准备下一阶段 PostgreSQL 驱动、连接池配置和部署环境变量策略；仍不接入真实支付、物流或 LLM。

## 阶段结束提醒

阶段结束提醒只适用于完整里程碑或大阶段完成后。阶段 5 内部的 Harness Eval、Dashboard、生产化预留点、自检属于同一阶段的连续子任务，不需要每个子任务都新开会话。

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
