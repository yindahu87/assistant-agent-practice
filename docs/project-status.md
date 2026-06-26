# 项目状态

更新时间：2026-06-26

## 当前阶段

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

阶段 5 已完成总体验收。下一步唯一任务：整理当前 git diff，决定提交策略或继续进入下一阶段规划。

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
- 工作区包含多轮未提交改动和未跟踪文件，进入提交或下一阶段前应先整理 diff。

当前 git diff / 分支状态：

- 当前分支：`codex/spec-ecommerce-agent`。
- 工作区包含阶段 4、阶段 5 Harness Eval、Dashboard Metrics、Production Readiness 和本次文档自检的未提交改动。
- 未跟踪目录/文件仍包含 `.idea/`、`backend/src/customer_agent/api/memory.py`、`backend/src/customer_agent/eval/`、`backend/src/customer_agent/guardrails/`、`backend/src/customer_agent/production_readiness/`、`backend/tests/test_eval_harness.py`、`backend/tests/test_memory_api.py`、`backend/tests/test_output_guardrail.py`、`backend/tests/test_production_readiness_api.py`。

下一步唯一任务：整理当前 git diff，决定提交策略或继续进入下一阶段规划。
