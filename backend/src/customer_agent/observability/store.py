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
        return ConversationObservabilitySnapshot(
            conversation_id=conversation_id,
            trace_id=self._trace_ids.get(conversation_id),
            trace_steps=list(self._trace_steps.get(conversation_id, [])),
            audit_events=list(self._audit_events.get(conversation_id, [])),
            metrics=dict(self._metrics.get(conversation_id, Counter())),
        )


observability_store = ObservabilityStore()