# 企业级电商客服 Agent 技术栈

本项目按“生产方向学习项目”设计，但不把所有生产组件一次性塞进 MVP。技术栈分三层：

- `MVP 必须落地`：第一阶段直接实现或安装，保证项目能跑、能测、能解释架构。
- `架构预留`：代码用接口和配置预留，MVP 可用轻量替代品。
- `生产增强`：二期或真实生产部署时接入。

## 1. 后端与 API

| 类别 | MVP 必须落地 | 架构预留 / 生产增强 | 用途 |
|---|---|---|---|
| Python 运行时 | Python 3.12+ | 固定 `.python-version` 或容器镜像 | 后端主运行时 |
| Web 框架 | FastAPI | Uvicorn/Gunicorn 部署组合 | API、健康检查、Agent 入口 |
| 数据校验 | Pydantic v2 | 统一 request/response schema | Tool args、审批单、审计事件、eval case |
| ORM | SQLAlchemy 2.x | Alembic 迁移 | 结构化数据访问和后续 PostgreSQL 迁移 |
| 配置 | pydantic-settings | `.env` / 环境变量 / secrets manager | 本地与生产配置隔离 |

## 2. 数据库、向量检索、缓存和队列

| 类别 | MVP 必须落地 | 架构预留 / 生产增强 | 用途 |
|---|---|---|---|
| 关系数据库 | SQLite | PostgreSQL 18+ | MVP 本地简单运行；生产承载订单、退款、审批、审计、指标 |
| 向量数据库 | 先不用真实向量库 | PostgreSQL + pgvector；规模变大后可评估 Qdrant/Milvus | RAG 语义检索、政策条款召回 |
| 全文检索 | SQLite FTS 或关键词检索 | PostgreSQL full text search | MVP 政策检索、FAQ 检索 |
| 缓存 | 可先用进程内缓存 | Redis | 会话短缓存、限流、幂等快速检查、指标聚合 |
| 队列 | 可先同步执行 | Celery + Redis/RabbitMQ | 文档解析、embedding 生成、批量 eval、告警任务 |
| 定时任务 | 可先手动触发 | Celery Beat / APScheduler | 定期 Model Quality Eval、指标汇总、过期审批扫描 |

数据库策略：MVP 代码必须通过 repository/service 接口访问数据，不把 SQLite 细节写死在业务逻辑里。这样后续从 SQLite 切到 PostgreSQL 不需要重写 Agent 逻辑。

向量策略：MVP 第一阶段不引入真实向量库，但 RAG 模块必须保留 `Retriever` 接口和 `document_id/version/citation` 字段。二期优先使用 PostgreSQL + pgvector，减少学习项目的基础设施数量。

## 3. Agent、LLM、RAG 与文档解析

| 类别 | MVP 必须落地 | 架构预留 / 生产增强 | 用途 |
|---|---|---|---|
| Agent Loop | 纯 Python bounded loop | 后续可对照 LangGraph | 让状态机、Tool Runtime、Guardrails、Audit/Eval 透明可学 |
| LLM | Mock LLM / 规则响应 | OpenAI-compatible LLM provider 接口 | 先验证工程骨架，再接真实模型 |
| RAG 检索 | 关键词 / SQLite FTS | PostgreSQL + pgvector | 售后政策、物流 FAQ、话术规范检索 |
| Embedding | Mock embedding 接口 | 真实 embedding provider | 二期生成政策向量 |
| 文档解析 | Markdown/JSON mock 政策 | Docling 或 Unstructured；PDF 可用 pypdf/PyMuPDF 辅助 | 把 PDF、Word、HTML、FAQ 转成知识库文档 |
| 引用校验 | 固定测试用例校验 citation | citation accuracy dashboard | 防止引用过期条款或无来源话术 |

文档解析策略：MVP 用结构化 mock 文档，不在第一阶段解析复杂文件。二期再接 Docling 或 Unstructured，把文档解析放进队列任务，解析结果进入 `knowledge_documents`。

## 4. Guardrails、安全与隐私

| 类别 | MVP 必须落地 | 架构预留 / 生产增强 | 用途 |
|---|---|---|---|
| PII 脱敏 | 规则 + 正则 | Presidio 或自研分类器 | 手机号、地址、邮箱等脱敏 |
| Input Guardrail | 确定性规则 | 模型辅助风险分类 | 注入攻击、投诉、威胁、法律风险拦截 |
| Output Guardrail | 确定性规则 | 模型辅助一致性检查 | PII 泄漏、越权承诺、政策冲突拦截 |
| Tool Guardrail | Tool Runtime 硬门控 | 策略配置后台 | 高风险工具审批、幂等和越权阻断 |
| 权限 | 角色枚举 + 后端校验 | RBAC/ABAC | 用户、Agent、人工客服、主管、管理员边界 |

## 5. Observability、Audit 和 Metrics

| 类别 | MVP 必须落地 | 架构预留 / 生产增强 | 用途 |
|---|---|---|---|
| Tracing | 应用级 trace/span 表 | OpenTelemetry | 单次请求内部链路定位 |
| Audit | append-only audit event | WORM 存储 / 外部审计系统 | 高风险动作证据链 |
| Metrics | metrics event 表 + 聚合查询 | Prometheus + Grafana | blocked rate、latency、handoff、guardrail、RAG 指标 |
| Alert | 后台模拟告警列表 | Alertmanager / 企业 IM | 工具阻断率、错误率、引用准确率告警 |
| 日志 | 结构化 JSON 日志 | ELK / Loki | 调试和运行排障 |

## 6. 测试技术栈

| 测试层 | MVP 工具 | 生产增强 | 覆盖内容 |
|---|---|---|---|
| 后端单元测试 | pytest | pytest-cov | policy、risk、guardrails、Tool Runtime、Memory、Approval |
| API 测试 | FastAPI TestClient / httpx | Schemathesis 可选 | API contract、错误返回、权限边界 |
| 前端单元测试 | Vitest | Testing Library | 组件和 API client |
| E2E 测试 | Playwright | CI 多浏览器矩阵 | 用户退款成功、转人工、审批流、审计页 |
| Agent Harness Eval | pytest + 固定 case JSON | CI gate | Intent、Tool Selection、Forbidden Tool、Tool Chain、Approval、Guardrail、RAG、Memory、Failure、E2E Scenario |
| Model Quality Eval | 独立 eval runner | 定期任务 + 报告 | 真实模型输出质量、引用准确性、多轮鲁棒性 |
| 负载/性能 | 可先不做 | k6 / Locust | p95/p99 latency、队列积压、缓存命中 |
| 静态检查 | ruff | mypy/pyright | Python 代码质量和类型边界 |

## 7. 前端技术栈

| 类别 | MVP 必须落地 | 架构预留 / 生产增强 | 用途 |
|---|---|---|---|
| 框架 | React 19 + TypeScript | 路由和状态管理按页面复杂度引入 | 用户聊天、工单队列、审计详情、指标面板 |
| 构建 | Vite + pnpm | CI build cache | 快速本地开发 |
| 样式 | CSS Modules 或普通 CSS | 组件库后续再选 | 避免早期被 UI 框架绑死 |
| 图表 | 先用表格/简单 SVG | Recharts/ECharts | Metrics dashboard |
| E2E | Playwright | 多浏览器 CI | 关键业务流验证 |

## 8. 分阶段落地

| 阶段 | 技术栈目标 |
|---|---|
| 阶段 1：架构基础 | Python/FastAPI、Pydantic、pytest、React/Vite shell、模块接口、Tool Runtime/Approval/Memory 合约 |
| 阶段 2：核心售后流程 | SQLite 数据模型、mock 支付、Guardrails、RAG 关键词检索、Audit/Tracing/Metrics 事件 |
| 阶段 3：可观测和 Eval | Harness Eval、Dashboard、Alert、Playwright E2E |
| 阶段 4：生产化增强 | PostgreSQL、pgvector、Redis、Celery、文档解析、真实 LLM、OpenTelemetry、Prometheus/Grafana |

## 9. 当前决策

当前不把 PostgreSQL、pgvector、Redis、Celery、Docling、Playwright 全部放进第一阶段依赖安装。第一阶段先把接口、模块边界和测试骨架定住；后续阶段按需接入这些组件。这样既能保持本地启动简单，也不会把架构做成无法生产化的玩具 Demo。
