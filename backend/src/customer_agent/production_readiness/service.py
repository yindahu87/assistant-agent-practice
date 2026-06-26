from customer_agent.core.config import Settings
from customer_agent.production_readiness.schemas import (
    ProductionReadinessItem,
    ProductionReadinessResponse,
)


def build_production_readiness(settings: Settings) -> ProductionReadinessResponse:
    return ProductionReadinessResponse(
        environment=settings.environment,
        items=[
            ProductionReadinessItem(
                key="postgresql",
                status="reserved",
                current_mode="sqlite_or_in_memory",
                target="PostgreSQL for cases, approvals, audit events, metrics, and eval results",
                boundary="repository/service boundary; business logic must not depend on database vendor details",
                risk="schema migrations, transaction boundaries, and audit retention must be designed before production data",
            ),
            ProductionReadinessItem(
                key="pgvector",
                status="reserved",
                current_mode="mock_policy_lookup",
                target="PostgreSQL pgvector-backed retrieval for policy and FAQ evidence",
                boundary="RAG retriever returns policy_id, version, citation, and confidence before refund decisions",
                risk="retrieval mistakes can produce wrong policy evidence, so citations and eval coverage are required",
            ),
            ProductionReadinessItem(
                key="redis",
                status="reserved",
                current_mode="process_memory",
                target="Redis for short session cache, idempotency, rate limiting, and metric aggregation",
                boundary="cache access stays behind infrastructure adapters; authoritative state remains in persistent stores",
                risk="cache loss and stale entries must not corrupt approvals, refunds, or audit records",
            ),
            ProductionReadinessItem(
                key="queue",
                status="reserved",
                current_mode="synchronous_execution",
                target="Celery or compatible queue for document parsing, embeddings, eval runs, alerts, and expiry scans",
                boundary="queued jobs must be idempotent and must emit audit/observability events",
                risk="retries can duplicate side effects unless idempotency keys and execution records are enforced",
            ),
            ProductionReadinessItem(
                key="document_parser",
                status="reserved",
                current_mode="structured_mock_policy",
                target="Docling or Unstructured pipeline for policy documents and support knowledge",
                boundary="parsed documents become versioned knowledge records with citation anchors",
                risk="unversioned or low-quality parsing can break auditability and policy traceability",
            ),
            ProductionReadinessItem(
                key="llm_provider",
                status="mocked",
                current_mode="mock_agent",
                target="OpenAI-compatible LLM provider behind an orchestrator adapter",
                boundary="LLM proposes actions only; Tool Runtime performs validation, approval checks, execution, and audit",
                risk="non-deterministic output requires guardrails, evals, tracing, and cost controls before production",
            ),
            ProductionReadinessItem(
                key="business_adapters",
                status="mocked",
                current_mode="mock_order_payment_logistics_refund",
                target="real ecommerce, payment, refund, logistics, and customer account adapters",
                boundary="all side-effecting adapters must be called only through Tool Runtime with approval and idempotency",
                risk="incorrect adapter permissions or retries can cause financial, logistics, or account-impacting incidents",
            ),
            ProductionReadinessItem(
                key="observability_exporters",
                status="reserved",
                current_mode="in_memory_observability_store",
                target="OpenTelemetry, Prometheus, and Grafana exporters for traces, metrics, and alerts",
                boundary="exporters receive structured trace, audit, metrics, eval, and guardrail events",
                risk="missing correlation IDs or metric cardinality controls will make incidents hard to investigate",
            ),
        ],
    )
