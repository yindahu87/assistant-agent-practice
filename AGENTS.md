# AGENTS.md

## 语言与沟通

- 默认使用简体中文回复。
- 命令、路径、API 名称、代码标识符保持原文。
- 做出具体变更后，必须向用户解释这一步的意义和作用：说明改了什么、为什么要改、它在系统中的作用是什么。尤其是接口字段、证据链、安全护栏、审计、审批、策略和数据可信度相关变更，不能只列结果；例如新增 `policy_id`、`version`、`citation` 时，要解释它们分别用于政策身份、版本追踪和可审计引用。
- 每次进行改动后，必须告诉用户：改动了什么、作用是什么、用户应该如何验证这份改动的效果。目标是在项目推进中带用户学习完整工程链路，而不是只把任务做完。
- 每次完成一个明确工程阶段后，必须提醒用户：本轮工程阶段已结束，建议新开会话执行新的工程阶段。
- 阶段内的 Task、子任务、文档更新、提交整理不等于完整工程阶段结束；完成这类子任务时不要提醒用户新开会话。

## 项目目标

本仓库是一个面向生产方向学习的企业级电商客服 Agent MVP。第一期聚焦售后高频场景，重点不是替代完整客服中心，而是做出可审计、可接管、可评估的 Agent 工程骨架。

## 必须保留的工程文档

- `docs/product-spec.md`：要做什么、不做什么、业务边界。
- `docs/plan.md`：里程碑、任务拆分、验收条件。
- `docs/project-status.md`：当前做到哪里、下一步是什么。
- `docs/decisions.md`：关键设计决策及原因。

## 开发规则

- 不把高风险动作直接交给模型执行；必须通过 Tool Runtime 和 HITL Approval。
- 资金、物流、权益、风控、投诉升级类动作必须可审计。
- 用户输入、模型推断、工具结果、人工审批、政策来源必须区分可信度。
- 前端不是静态 Demo，关键能力必须能通过 UI 验证。
- 每个阶段结束时同步更新 `docs/project-status.md`。

## 里程碑结束收尾规则

每个工程阶段或当前里程碑结束后，必须停止继续开发，不要顺手新增功能。必须先更新 `docs/project-status.md`，并写清：

1. 当前完成的里程碑与已验收功能。
2. 修改过的核心文件及职责。
3. 已执行的测试、构建命令及结果。
4. 关键设计决策与原因。
5. 当前遗留问题、风险和未完成项。
6. 下一会话应执行的唯一下一步。
7. 当前 git diff / 分支状态。

更新后，必须根据 `docs/project-status.md` 做一次简短自检，只核对状态、风险、下一步和 git diff 是否一致，不新增功能。

## 本地启动

后端：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m uvicorn customer_agent.main:create_app --factory --host 127.0.0.1 --port 8000
Pop-Location
```

前端：

```powershell
Push-Location frontend
pnpm dev --host 127.0.0.1 --port 5173
Pop-Location
```

前端 Vite 会把 `/api` 代理到 `http://127.0.0.1:8000`，所以完整交互需要前后端都启动。

## 验证命令

后端：

```powershell
Push-Location backend
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m pytest
Pop-Location
```

前端：

```powershell
Push-Location frontend
pnpm test
pnpm build
Pop-Location
```
