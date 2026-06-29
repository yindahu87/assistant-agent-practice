# 关键设计决策

## 1. 先做工程骨架，再接真实模型

决策：MVP 使用 mock Agent / 规则 Agent，先把 Tool Runtime、Approval、Audit、Tracing、Eval 跑通。

原因：真实 LLM 会引入不确定性。如果工程骨架不稳定，无法判断问题来自模型、工具、数据还是流程。

## 2. 500 元作为自动退款边界

决策：小于或等于 500 元且未命中高风险信号时，允许进入自动处理候选；超过 500 元必须 HITL Approval。

原因：资金动作有真实业务成本，需要可解释、可审批、可审计的边界。

## 3. 高风险场景必须转人工或审批

决策：投诉、威胁、法律问题、差评风险、账户异常、高金额订单必须停止自动执行。

原因：这些场景涉及品牌、法律、风控和资金风险，不能由 Agent 自动闭环。

## 4. 模型不能直接执行工具

决策：模型只能提出工具调用意图，真正执行必须经过 Tool Runtime。

原因：Tool Runtime 是防越权、防错参、防重复执行、防未审批执行的硬边界。

## 5. 审批不是按钮 Demo，而是工作台

决策：HITL 区域必须展示完整业务证据，并记录审批人、审批意见、审批时间和审批结果。

原因：审批人需要依据订单、支付、物流、政策和风险原因做判断；审批结果必须形成证据链。

## 6. 审批通过后仍需受控执行

决策：approval_approved 只代表允许进入执行阶段，不代表工具可以绕过 runtime。

原因：执行阶段仍需要幂等、handler、audit 等控制。

## 7. 前端不应长期承载业务 mock 判断

决策：短期允许前端 fallback 展示，但下一阶段应把会话队列和业务状态统一迁移到后端 mock API。

原因：企业级控制台必须以服务端状态为准，否则切换会话、审计、指标和审批会出现前后端不一致。

## 8. 保留轻量技术栈，但预留生产组件

决策：第一阶段不强制接入 PostgreSQL、pgvector、Redis、Celery、真实文档解析和真实 LLM，但在架构和文档中保留位置。

原因：项目是学习型生产方向 MVP，早期要可运行、可理解、可测试，同时不能把架构做死成玩具 Demo。

## 9. 大阶段结束时提醒上下文切换

决策：完整里程碑或大阶段结束时提醒用户考虑新开会话；同一大阶段内的连续子任务不需要反复提醒新开会话。

原因：长会话容易积累历史上下文和局部假设，阶段性新开会话可以降低上下文污染；但同一阶段内连续推进时，反复提醒会干扰执行节奏，应以 `docs/project-status.md` 作为状态边界。

## 10. 生产化先做持久化边界，再切真实 PostgreSQL

决策：生产化阶段第一步先把审批单、执行幂等键、审计事件和核心指标从进程内状态迁移到 repository/service 边界，并使用 SQLite-backed 实现验证行为；随后再把 `CUSTOMER_AGENT_DATABASE_URL` 切到 PostgreSQL。

原因：当前最大风险不是数据库品牌，而是高风险动作证据链和幂等状态会随进程重启丢失。先稳定持久化边界，可以在不引入外部依赖和凭证风险的前提下验证业务行为；后续切 PostgreSQL 时只替换配置和迁移层，不重写 Agent 编排、审批和 Tool Runtime。

## 11. Alembic migrations are the production schema source of truth

决策：`Base.metadata.create_all` 只保留为本地 SQLite MVP bootstrap 和测试辅助；进入 PostgreSQL 或任何长期运行环境时，schema 必须通过 Alembic migration 管理。

原因：审批、执行幂等、审计和指标都是可审计证据链。生产 schema 必须可版本化、可回滚、可审查，不能依赖应用导入时隐式建表。

## 12. PostgreSQL 接入前先冻结驱动、连接池和环境变量策略

决策：真实 PostgreSQL 接入前，先把驱动选择、SQLAlchemy 连接池参数、部署环境变量、凭证注入方式和迁移检查策略写成计划；后续实现只能通过这些边界接入，不在业务模块中散落数据库配置。

原因：数据库连接配置会影响审批、幂等、审计和指标这条证据链的可靠性。先冻结策略可以避免把凭证、连接池调优、迁移检查和业务逻辑混在一起，也能确保非 SQLite 环境不会绕过 Alembic 直接运行在未知 schema 上。

## 13. PostgreSQL 集成测试先走本地 Docker Compose

决策：真实 PostgreSQL 集成测试环境先采用本地 Docker Compose 作为 opt-in 验证路径；默认 `pytest` 和现有 CI gate 继续使用 SQLite 与 mocked URL / Alembic 状态测试。CI service container 等仓库存在明确 CI workflow 后再接入。

原因：本地 Docker Compose 能最小化验证真实 `psycopg` driver、SQLAlchemy engine 分支、Alembic migration、启动 schema check 和持久化 repository 行为，同时不要求每个开发者或默认测试环境都具备 Docker。CI service container 是长期正确方向，但在 CI 平台和 workflow 尚未固化前接入会把测试环境决策与 CI 形态决策混在一起。
