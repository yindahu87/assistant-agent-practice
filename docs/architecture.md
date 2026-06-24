# 企业级电商客服 Agent 架构总览

## 目标

本项目是面向生产方向的电商客服 Agent 学习型 MVP。第一阶段聚焦售后高频场景，优先打通“可审计、可接管、可评估”的低金额退款和人工审批基础能力，而不是一次性替代完整客服中心。

核心原则：

- Agent 可以收集事实、生成建议、请求工具调用。
- 模型不能直接执行工具。
- 所有工具调用必须经过 Tool Runtime 的硬门控。
- 高风险动作必须进入 HITL 审批或转人工。
- 用户声明和模型推断不能无条件进入长期记忆。
- 资金、权益、隐私、审批、审计链路必须可追溯。

## 后端模块边界

- `api`：FastAPI 路由层，只做 HTTP 适配，不承载业务决策。
- `core`：配置、数据库连接等基础设施入口。
- `domain`：稳定业务枚举、ID 生成和跨模块共享契约。
- `orchestrator`：后续承载有界 Agent loop 和状态流转；只决定下一步，不直接执行工具。
- `tool_runtime`：唯一允许执行工具的模块，负责 registered、allowed、valid args、approval、idempotency、execute handler、audit。
- `approval`：HITL 审批单、审批状态和审批决策。
- `guardrails`：后续承载输入/输出护栏，负责注入攻击、PII、越权承诺和政策冲突拦截。
- `memory`：记忆来源可信度、写入准入、长期记忆提升规则和 prompt 注入策略。
- `rag`：后续承载政策检索和 citation 证据，不直接做退款最终决策。
- `observability`：后续承载 trace span、audit event、metrics event。
- `evals`：后续承载 Harness Eval、Model Quality Eval 和线上监控指标 schema。

## Tool Runtime 规则

模型输出只能表达“想调用哪个工具、带什么参数”。真正执行前必须依次通过：

1. `registered?`：工具是否存在。
2. `allowed?`：工具是否在当前 intent 的 `allowed_tools` 中。
3. `valid args?`：参数是否满足工具 schema。
4. `approval?`：高风险动作是否已经人工审批通过。
5. `idempotency?`：有副作用动作是否重复执行。
6. `execute handler`：调用真实业务系统或 mock adapter。
7. `audit`：成功、失败、拦截都写入审计事件。

当前代码已落地前四类基础契约；幂等、真实 handler 和审计落库将在后续退款流程计划中实现。

## HITL 与 Memory

审批模块当前使用内存存储，字段已包含 `trace_id`、业务对象、脱敏参数、政策依据、建议和过期时间。后续会替换为数据库持久化，并接入人工客服控制台。

Memory 模块当前先落地硬规则：`user_input` 和 `agent_inference` 这类低可信来源不能直接写入 `long_term`。后续会继续实现来源可信度评分、记忆提升、记忆注入白名单和污染回滚。

## 技术栈

中文技术栈决策维护在 `docs/technology-stack.md`。MVP 直接落地 Python 3.12、FastAPI、Pydantic v2、SQLAlchemy、SQLite、pytest、ruff、React、TypeScript、Vite、Vitest；生产增强预留 PostgreSQL、pgvector、Redis、Celery、Docling/Unstructured、Playwright、OpenTelemetry、Prometheus 和 Grafana。

## 测试与 Eval

测试与 Eval 策略维护在 `docs/testing-strategy.md`，明确区分：

- `Harness Eval`：CI 中验证工程骨架可靠。
- `Model Quality Eval`：接入真实模型后验证输出质量。
- `Production Monitoring`：上线后监控 blocked rate、tool error rate、handoff rate、RAG 命中率、引用准确率、延迟和成本。

当前已落地后端 pytest 和 ruff 验证；后续会补齐 guardrails、RAG、observability、eval runner 和端到端流程测试。
