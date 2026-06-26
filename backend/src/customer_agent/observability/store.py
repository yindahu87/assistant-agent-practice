from collections import Counter, defaultdict

from customer_agent.approval.schemas import ApprovalRequest, ControlledToolExecutionResponse
from customer_agent.core.database import SessionLocal, initialize_database
from customer_agent.orchestrator.schemas import AgentMessageResponse
from customer_agent.observability.schemas import (
    ConversationObservabilitySnapshot,
    ObservabilityAuditEvent,
    ObservabilityTraceStep,
)
from customer_agent.persistence.repositories import ObservabilityRepository


class ObservabilityStore:
    def __init__(self, repository: ObservabilityRepository | None = None) -> None:
        self._repository = repository or ObservabilityRepository(SessionLocal)
        self._trace_ids: dict[str, str] = {}
        self._trace_steps: dict[str, list[ObservabilityTraceStep]] = defaultdict(list)
        self._audit_events: dict[str, list[ObservabilityAuditEvent]] = defaultdict(list)
        self._metrics: dict[str, Counter[str]] = defaultdict(Counter)

    def record_agent_response(self, response: AgentMessageResponse) -> None:
        conversation_id = response.conversation_id
        self._trace_ids[conversation_id] = response.trace_id
        self._trace_steps[conversation_id] = [
            ObservabilityTraceStep(name=step.name, status=step.status, detail=step.detail)
            for step in response.trace_steps
        ]
        for event in response.audit_events:
            self.record_audit_event(
                conversation_id,
                ObservabilityAuditEvent(
                    action=event.action,
                    actor=event.actor,
                    detail=event.detail,
                    trace_id=response.trace_id,
                    resource_type=event.resource_type,
                    resource_id=event.resource_id,
                ),
            )
        self.increment_metric(conversation_id, "request_count")
        self.increment_metric(conversation_id, f"intent_{response.intent}_count")
        if response.approval_status == "approval_pending":
            self.increment_metric(conversation_id, "approval_pending_count")
        if response.tool_status == "blocked":
            self.increment_metric(conversation_id, "tool_blocked_count")
        if response.input_guardrail.status == "blocked":
            self.increment_metric(conversation_id, "guardrail_blocked_count")
        if response.output_guardrail.status == "blocked":
            self.increment_metric(conversation_id, "output_guardrail_blocked_count")
        else:
            self.increment_metric(conversation_id, "output_guardrail_passed_count")
        if any(step.name == "RAG Retrieval" and step.status in {"hit", "命中政策"} for step in response.trace_steps):
            self.increment_metric(conversation_id, "rag_hit_count")
        self.increment_metric(
            conversation_id,
            "tool_success_count",
            sum(1 for call in response.tool_calls if call.status == "success"),
        )

    def record_approval_decision(self, approval: ApprovalRequest) -> None:
        action = "approval.approved" if approval.approval_status == "approval_approved" else "approval.rejected"
        decided_at = approval.decided_at.isoformat() if approval.decided_at else ""
        detail = (
            f"approver={approval.approver_id or ''}; "
            f"decided_at={decided_at}; "
            f"comment={approval.decision_comment or ''}"
        )
        self.record_audit_event(
            approval.conversation_id,
            ObservabilityAuditEvent(
                action=action,
                actor="approver",
                detail=detail,
                trace_id=approval.trace_id,
                resource_type=approval.resource_type,
                resource_id=approval.resource_id,
            )
        )
        metric_name = "approval_approved_count" if approval.approval_status == "approval_approved" else "approval_rejected_count"
        self.increment_metric(approval.conversation_id, metric_name)

    def record_execution(self, conversation_id: str, execution: ControlledToolExecutionResponse) -> None:
        self.record_audit_event(
            conversation_id,
            ObservabilityAuditEvent(
                action=execution.audit_event.action,
                actor=execution.audit_event.actor,
                detail=execution.audit_event.detail,
                trace_id=execution.trace_id,
                resource_type=execution.audit_event.resource_type,
                resource_id=execution.audit_event.resource_id,
            )
        )
        if execution.status == "success":
            self.increment_metric(conversation_id, "tool_execute_success_count")
        else:
            self.increment_metric(conversation_id, "tool_blocked_count")

    def record_audit_event(self, conversation_id: str, event: ObservabilityAuditEvent) -> None:
        self._audit_events[conversation_id].append(event)
        self._repository.append_audit_event(conversation_id, event)

    def increment_metric(self, conversation_id: str, metric_name: str, amount: int = 1) -> None:
        self._metrics[conversation_id][metric_name] += amount
        self._repository.increment_metric(conversation_id, metric_name, amount)

    def clear(self) -> None:
        self._trace_ids.clear()
        self._trace_steps.clear()
        self._audit_events.clear()
        self._metrics.clear()
        self._repository.clear()

    def snapshot(self, conversation_id: str) -> ConversationObservabilitySnapshot:
        metrics = dict(self._metrics.get(conversation_id, Counter()))
        if not metrics:
            metrics = self._repository.get_metrics(conversation_id)
        audit_events = list(self._audit_events.get(conversation_id, []))
        if not audit_events:
            audit_events = self._repository.list_audit_events(conversation_id)
        return ConversationObservabilitySnapshot(
            conversation_id=conversation_id,
            trace_id=self._trace_ids.get(conversation_id),
            trace_steps=list(self._trace_steps.get(conversation_id, [])),
            audit_events=audit_events,
            metrics=self._with_dashboard_metrics(metrics),
        )

    def _with_dashboard_metrics(self, metrics: dict[str, int]) -> dict[str, int | float]:
        request_count = metrics.get("request_count", 0)
        tool_attempt_count = metrics.get("tool_success_count", 0)
        handoff_count = (
            metrics.get("approval_pending_count", 0)
            + metrics.get("guardrail_blocked_count", 0)
        )

        dashboard_metrics: dict[str, int | float] = dict(metrics)
        dashboard_metrics["tool_success_rate"] = self._rate(metrics.get("tool_success_count", 0), tool_attempt_count)
        dashboard_metrics["tool_blocked_rate"] = self._rate(metrics.get("tool_blocked_count", 0), request_count)
        dashboard_metrics["approval_pending_rate"] = self._rate(metrics.get("approval_pending_count", 0), request_count)
        dashboard_metrics["guardrail_blocked_rate"] = self._rate(metrics.get("guardrail_blocked_count", 0), request_count)
        dashboard_metrics["rag_hit_rate"] = self._rate(metrics.get("rag_hit_count", 0), request_count)
        dashboard_metrics["handoff_rate"] = self._rate(handoff_count, request_count)
        dashboard_metrics.setdefault("latency_ms_p95", 0)
        dashboard_metrics.setdefault("token_usage_total", 0)
        return dashboard_metrics

    @staticmethod
    def _rate(numerator: int, denominator: int) -> float:
        if denominator <= 0:
            return 0.0
        return round(numerator / denominator, 4)


initialize_database()
observability_store = ObservabilityStore()
