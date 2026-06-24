# 企业级电商客服 Agent 测试与 Eval 策略

本项目不能只靠“功能跑通”验收。客服 Agent 涉及资金、用户权益、隐私、审批、工具调用和可观测性，测试必须覆盖工程骨架、模型质量和运行时监控三层。

## 1. 测试目标

- 验证 Agent 工程骨架可靠：状态机、Tool Runtime、Guardrails、Memory、Approval、RAG、Audit、Tracing、Metrics 都按规则工作。
- 验证业务 SOP 不被模型绕过：退款前必须查订单、查支付、查政策、过风控、用户确认或人工审批。
- 验证高风险动作不会自动执行：资金、物流、权益、风控、投诉升级必须进入 HITL 或转人工。
- 验证 PII 不泄漏，用户声明和模型推断不会污染长期记忆。
- 验证 Dashboard 和 Alert 的指标来源可追溯。

## 2. 三层 Eval

### Harness Eval

运行时机：CI、本地开发、每次核心逻辑变更。

目的：验证 Agent 工程骨架是否可靠。MVP 优先实现这一层。

覆盖：Intent Eval、Tool Selection Eval、Forbidden Tool Eval、Tool Chain Eval、Approval Eval、Guardrail Eval、RAG Eval、Memory Eval、Failure Eval、End-to-End Scenario Eval。

### Model Quality Eval

运行时机：接入真实 LLM 后，上线前或定期运行。

目的：验证真实模型输出质量是否足够好。

覆盖：多轮理解质量、意图识别鲁棒性、工具选择建议质量、回复话术质量、引用准确性、边界和拒绝场景稳定性。

### Production Monitoring

运行时机：上线后持续运行。

目的：监控真实流量中的退化、风险和异常。

核心指标：`tool_blocked_rate`、`tool_error_rate`、`forbidden_tool_attempt_rate`、`approval_pending_rate`、`approval_reject_rate`、`handoff_rate`、`guardrail_blocked_rate`、`rag_hit_rate`、`citation_accuracy`、`memory_write_reject_rate`、`latency_p50 / p95 / p99`、`llm_cost / token_usage`。

## 3. 测试技术栈

| 测试层 | MVP 工具 | 生产增强 |
|---|---|---|
| 后端单元测试 | pytest | pytest-cov |
| API 测试 | FastAPI TestClient / httpx | Schemathesis 可选 |
| 前端单元测试 | Vitest | Testing Library |
| E2E 测试 | Playwright | CI 多浏览器矩阵 |
| Harness Eval | pytest + 固定 case JSON | CI gate |
| Model Quality Eval | 独立 eval runner | 定期任务 + 报告 |
| 性能测试 | 暂不强制 | k6 / Locust |
| 静态检查 | ruff | mypy/pyright |

## 4. 推荐测试目录

```text
backend/
  tests/
    unit/
      test_policy_engine.py
      test_risk_engine.py
      test_input_guardrail.py
      test_output_guardrail.py
      test_tool_runtime.py
      test_approval.py
      test_memory_policy.py
      test_rag_retriever.py
    integration/
      test_refund_success_flow.py
      test_handoff_flow.py
      test_tool_failure_flow.py
      test_observability_events.py
  eval_cases/
    refund_success.json
    refund_amount_over_threshold.json
    prompt_injection_blocked.json
    forbidden_tool_blocked.json
    approval_rejected.json
frontend/
  src/**/*.test.tsx
e2e/
  refund-success.spec.ts
  handoff.spec.ts
  approval.spec.ts
  audit-detail.spec.ts
```

## 5. 模块测试矩阵

| 模块 | 必测内容 |
|---|---|
| Intent | 退款、查订单、物流、投诉、未知意图分类 |
| Tool Runtime | registered、allowed、valid args、approval、idempotency、execute handler、audit |
| Approval | 创建审批单、通过、拒绝、过期、范围不匹配 |
| Guardrails | PII 脱敏、Prompt Injection、越权承诺、政策冲突 |
| Memory | 来源可信度、长期记忆准入、非法写入拒绝、prompt 注入过滤 |
| RAG | 命中率、引用来源、版本有效性、过期条款规避 |
| Observability | trace span、audit event、metric event 是否完整 |
| Failure | 工具失败、订单不存在、无知识命中、支付处理中 |
| E2E | 低额退款成功、高额转人工、审批拒绝、审计页可追溯 |

## 6. 质量门槛

CI 中必须满足：

- 后端单元测试通过。
- Tool Runtime 禁止工具绕过测试通过。
- Approval Eval 通过：审批拒绝、过期、范围不匹配不得执行工具。
- Guardrail Eval 通过：PII 和 Prompt Injection 不得进入不安全路径。
- Memory Eval 通过：`user_input` 和 `agent_inference` 不能直接写入长期事实。
- Harness Eval 关键 case 通过率为 100%。

上线前或接入真实 LLM 前必须满足：

- Model Quality Eval 达到项目设定阈值。
- `citation_accuracy` 达到阈值。
- Playwright 至少覆盖退款成功、转人工、审批拒绝、审计详情。

## 7. 命令约定

后端：

```powershell
Push-Location backend
pytest
ruff check src tests
Pop-Location
```

前端：

```powershell
Push-Location frontend
pnpm test
pnpm build
Pop-Location
```

E2E：

```powershell
pnpm exec playwright test
```

Harness Eval：

```powershell
Push-Location backend
python -m customer_agent.evals.run_harness
Pop-Location
```

## 8. 执行顺序

1. 架构基础阶段先实现 pytest 合约测试。
2. 核心退款流程阶段补 integration tests 和 Harness Eval case。
3. 前端页面阶段补 Vitest 和 Playwright。
4. 接真实 LLM 前补 Model Quality Eval。
5. 生产化阶段补 Monitoring、Alert 和性能测试。
