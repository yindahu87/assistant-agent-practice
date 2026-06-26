from collections import Counter, defaultdict

from customer_agent.approval.schemas import ApprovalRequest, ControlledToolExecutionResponse
from customer_agent.orchestrator.schemas import AgentMessageResponse
from customer_agent.observability.schemas import (
    ConversationObservabilitySnapshot,
    ObservabilityAuditEvent,
    ObservabilityTraceStep,
)


class ObservabilityStore:
    def __init__(self) -> None:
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
            self._audit_events[conversation_id].append(
                ObservabilityAuditEvent(
                    action=event.action,
                    actor=event.actor,
                    detail=event.detail,
                    trace_id=response.trace_id,
                    resource_type=event.resource_type,
                    resource_id=event.resource_id,
                )
            )
        metrics = self._metrics[conversation_id]
        metrics["request_count"] += 1
        metrics[f"intent_{response.intent}_count"] += 1
        if response.approval_status == "approval_pending":
            metrics["approval_pending_count"] += 1
        if response.tool_status == "blocked":
            metrics["tool_blocked_count"] += 1
        if response.input_guardrail.status == "blocked":
            metrics["guardrail_blocked_count"] += 1
        if response.output_guardrail.status == "blocked":
            metrics["output_guardrail_blocked_count"] += 1
        else:
            metrics["output_guardrail_passed_count"] += 1
        if any(step.name == "RAG Retrieval" and step.status in {"hit", "命中政策"} for step in response.trace_steps):
            metrics["rag_hit_count"] += 1
        metrics["tool_success_count"] += sum(1 for call in response.tool_calls if call.status == "success")

    def record_approval_decision(self, approval: ApprovalRequest) -> None:
        action = "approval.approved" if approval.approval_status == "approval_approved" else "approval.rejected"
        decided_at = approval.decided_at.isoformat() if approval.decided_at else ""
        detail = (
            f"approver={approval.approver_id or ''}; "
            f"decided_at={decided_at}; "
            f"comment={approval.decision_comment or ''}"
        )
        self._audit_events[approval.conversation_id].append(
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
        self._metrics[approval.conversation_id][metric_name] += 1

    def record_execution(self, conversation_id: str, execution: ControlledToolExecutionResponse) -> None:
        self._audit_events[conversation_id].append(
            ObservabilityAuditEvent(
                action=execution.audit_event.action,
                actor=execution.audit_event.actor,
                detail=execution.audit_event.detail,
                trace_id=execution.trace_id,
                resource_type=execution.audit_event.resource_type,
                resource_id=execution.audit_event.resource_id,
            )
        )
        metrics = self._metrics[conversation_id]
        if execution.status == "success":
            metrics["tool_execute_success_count"] += 1
        else:
            metrics["tool_blocked_count"] += 1

    def snapshot(self, conversation_id: str) -> ConversationObservabilitySnapshot:
        metrics = dict(self._metrics.get(conversation_id, Counter()))
        return ConversationObservabilitySnapshot(
            conversation_id=conversation_id,
            trace_id=self._trace_ids.get(conversation_id),
            trace_steps=list(self._trace_steps.get(conversation_id, [])),
            audit_events=list(self._audit_events.get(conversation_id, [])),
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


observability_store = ObservabilityStore()
