import json
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from customer_agent.approval.schemas import ApprovalRequest
from customer_agent.observability.schemas import ObservabilityAuditEvent
from customer_agent.persistence.models import (
    ApprovalRequestRecord,
    AuditEventRecord,
    ControlledExecutionKeyRecord,
    MetricEventRecord,
)

SessionFactory = sessionmaker[Session] | Callable[[], Session]


class ApprovalRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def save(self, approval: ApprovalRequest) -> ApprovalRequest:
        with self._session_factory() as session:
            record = ApprovalRequestRecord(
                approval_id=approval.approval_id,
                trace_id=approval.trace_id,
                conversation_id=approval.conversation_id,
                action=approval.action,
                resource_type=approval.resource_type,
                resource_id=approval.resource_id,
                tool_name=approval.tool_name,
                args_masked_json=json.dumps(approval.args_masked, ensure_ascii=False),
                policy_basis_json=json.dumps(approval.policy_basis, ensure_ascii=False),
                recommendation=approval.recommendation,
                approval_status=approval.approval_status.value,
                approver_id=approval.approver_id,
                decision_comment=approval.decision_comment,
                decided_at=approval.decided_at,
                created_at=approval.created_at,
                expires_at=approval.expires_at,
            )
            session.merge(record)
            session.commit()
        return approval

    def get(self, approval_id: str) -> ApprovalRequest | None:
        with self._session_factory() as session:
            record = session.get(ApprovalRequestRecord, approval_id)
            if record is None:
                return None
            return ApprovalRequest(
                approval_id=record.approval_id,
                trace_id=record.trace_id,
                conversation_id=record.conversation_id,
                action=record.action,
                resource_type=record.resource_type,
                resource_id=record.resource_id,
                tool_name=record.tool_name,
                args_masked=json.loads(record.args_masked_json),
                policy_basis=json.loads(record.policy_basis_json),
                recommendation=record.recommendation,
                approval_status=record.approval_status,
                approver_id=record.approver_id,
                decision_comment=record.decision_comment,
                decided_at=record.decided_at,
                created_at=record.created_at,
                expires_at=record.expires_at,
            )

    def clear(self) -> None:
        with self._session_factory() as session:
            session.query(ApprovalRequestRecord).delete()
            session.commit()


class ExecutionRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def reserve_idempotency_key(
        self,
        *,
        idempotency_key: str,
        approval_id: str,
        tool_name: str,
        trace_id: str,
    ) -> bool:
        with self._session_factory() as session:
            session.add(
                ControlledExecutionKeyRecord(
                    idempotency_key=idempotency_key,
                    approval_id=approval_id,
                    tool_name=tool_name,
                    trace_id=trace_id,
                )
            )
            try:
                session.commit()
                return True
            except IntegrityError:
                session.rollback()
                return False

    def clear(self) -> None:
        with self._session_factory() as session:
            session.query(ControlledExecutionKeyRecord).delete()
            session.commit()


class ObservabilityRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def append_audit_event(self, conversation_id: str, event: ObservabilityAuditEvent) -> None:
        with self._session_factory() as session:
            session.add(
                AuditEventRecord(
                    conversation_id=conversation_id,
                    trace_id=event.trace_id,
                    action=event.action,
                    actor=event.actor,
                    detail=event.detail,
                    resource_type=event.resource_type,
                    resource_id=event.resource_id,
                )
            )
            session.commit()

    def list_audit_events(self, conversation_id: str) -> list[ObservabilityAuditEvent]:
        with self._session_factory() as session:
            records = session.scalars(
                select(AuditEventRecord)
                .where(AuditEventRecord.conversation_id == conversation_id)
                .order_by(AuditEventRecord.id.asc())
            ).all()
            return [
                ObservabilityAuditEvent(
                    action=record.action,
                    actor=record.actor,
                    detail=record.detail,
                    trace_id=record.trace_id,
                    resource_type=record.resource_type,
                    resource_id=record.resource_id,
                )
                for record in records
            ]

    def increment_metric(
        self,
        conversation_id: str,
        metric_name: str,
        amount: int = 1,
        source_key: str = "default",
    ) -> None:
        with self._session_factory() as session:
            record = session.scalar(
                select(MetricEventRecord).where(
                    MetricEventRecord.conversation_id == conversation_id,
                    MetricEventRecord.metric_name == metric_name,
                    MetricEventRecord.source_key == source_key,
                )
            )
            if record is None:
                record = MetricEventRecord(
                    conversation_id=conversation_id,
                    metric_name=metric_name,
                    metric_value=0,
                    source_key=source_key,
                )
                session.add(record)
            record.metric_value += amount
            record.updated_at = datetime.now(UTC)
            session.commit()

    def get_metrics(self, conversation_id: str) -> dict[str, int]:
        with self._session_factory() as session:
            records = session.scalars(
                select(MetricEventRecord).where(MetricEventRecord.conversation_id == conversation_id)
            ).all()
            metrics: dict[str, int] = {}
            for record in records:
                metrics[record.metric_name] = metrics.get(record.metric_name, 0) + record.metric_value
            return metrics

    def clear(self) -> None:
        with self._session_factory() as session:
            session.query(AuditEventRecord).delete()
            session.query(MetricEventRecord).delete()
            session.commit()
