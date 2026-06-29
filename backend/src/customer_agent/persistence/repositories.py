import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from customer_agent.approval.schemas import ApprovalRequest
from customer_agent.domain.enums import RefundStatus
from customer_agent.domain.ids import new_id
from customer_agent.observability.schemas import ObservabilityAuditEvent
from customer_agent.orchestrator.schemas import AgentMessageResponse
from customer_agent.persistence.models import (
    ApprovalRequestRecord,
    AgentMessageIdempotencyRecord,
    AuditEventRecord,
    ConversationMessageRecord,
    ConversationRecord,
    ControlledExecutionKeyRecord,
    MetricEventRecord,
    RefundRecordRow,
    RefundRequestRow,
)
from customer_agent.refunds.schemas import RefundRecord, RefundRecordCreate, RefundRequest, RefundRequestCreate

SessionFactory = sessionmaker[Session] | Callable[[], Session]


@dataclass(frozen=True)
class PersistedConversationMessage:
    message_id: str
    conversation_id: str
    sequence_no: int
    role: str
    content: str
    trace_id: str | None
    approval_id: str | None
    refund_request_id: str | None


@dataclass(frozen=True)
class PersistedConversationSnapshot:
    conversation_id: str
    case_id: str
    last_trace_id: str | None
    last_agent_response: dict
    messages: list[PersistedConversationMessage]


@dataclass(frozen=True)
class AgentMessageIdempotencyEntry:
    conversation_id: str
    customer_id_scope: str
    idempotency_key: str
    request_hash: str
    status: str
    trace_id: str | None
    approval_id: str | None
    refund_request_id: str | None
    response_json: str | None
    error_detail: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    expires_at: datetime


@dataclass(frozen=True)
class AgentMessageReservation:
    state: str
    entry: AgentMessageIdempotencyEntry | None = None


def sanitize_agent_response_for_conversation(response: AgentMessageResponse) -> dict:
    data = response.model_dump(mode="json")
    data["tool_results"] = {}
    refund_request = data.get("refund_request")
    if refund_request is not None:
        refund_request["confirmation_hash"] = None
    return data


class ConversationRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def append_turn(
        self,
        conversation_id: str,
        case_id: str,
        customer_message: str,
        agent_response: AgentMessageResponse,
    ) -> None:
        now = datetime.now(UTC)
        last_agent_response = sanitize_agent_response_for_conversation(agent_response)
        approval_id = agent_response.approval_id
        refund_request_id = (
            agent_response.refund_request.refund_request_id
            if agent_response.refund_request is not None
            else None
        )
        with self._session_factory() as session:
            conversation = session.get(ConversationRecord, conversation_id)
            if conversation is None:
                conversation = ConversationRecord(
                    conversation_id=conversation_id,
                    case_id=case_id,
                    last_trace_id=agent_response.trace_id,
                    last_agent_response_json=json.dumps(last_agent_response, ensure_ascii=False),
                    created_at=now,
                    updated_at=now,
                )
                session.add(conversation)
                session.flush()
                next_sequence = 1
            else:
                next_sequence = (
                    session.scalar(
                        select(ConversationMessageRecord.sequence_no)
                        .where(ConversationMessageRecord.conversation_id == conversation_id)
                        .order_by(ConversationMessageRecord.sequence_no.desc())
                    )
                    or 0
                ) + 1
                conversation.case_id = case_id
                conversation.last_trace_id = agent_response.trace_id
                conversation.last_agent_response_json = json.dumps(
                    last_agent_response,
                    ensure_ascii=False,
                )
                conversation.updated_at = now

            system_content = (
                f"intent={agent_response.intent} / risk={agent_response.risk} / "
                f"tool_status={agent_response.tool_status}"
            )
            rows = [
                ("customer", customer_message),
                ("agent", agent_response.reply),
                ("system", system_content),
            ]
            for offset, (role, content) in enumerate(rows):
                session.add(
                    ConversationMessageRecord(
                        message_id=new_id("msg"),
                        conversation_id=conversation_id,
                        sequence_no=next_sequence + offset,
                        role=role,
                        content=content,
                        trace_id=agent_response.trace_id,
                        approval_id=approval_id,
                        refund_request_id=refund_request_id,
                        created_at=now,
                    )
                )
            session.commit()

    def get_snapshot(self, conversation_id: str) -> PersistedConversationSnapshot | None:
        with self._session_factory() as session:
            conversation = session.get(ConversationRecord, conversation_id)
            if conversation is None:
                return None
            records = session.scalars(
                select(ConversationMessageRecord)
                .where(ConversationMessageRecord.conversation_id == conversation_id)
                .order_by(ConversationMessageRecord.sequence_no.asc())
            ).all()
            return PersistedConversationSnapshot(
                conversation_id=conversation.conversation_id,
                case_id=conversation.case_id,
                last_trace_id=conversation.last_trace_id,
                last_agent_response=json.loads(conversation.last_agent_response_json or "{}"),
                messages=[
                    PersistedConversationMessage(
                        message_id=record.message_id,
                        conversation_id=record.conversation_id,
                        sequence_no=record.sequence_no,
                        role=record.role,
                        content=record.content,
                        trace_id=record.trace_id,
                        approval_id=record.approval_id,
                        refund_request_id=record.refund_request_id,
                    )
                    for record in records
                ],
            )

    def clear(self) -> None:
        with self._session_factory() as session:
            session.query(ConversationMessageRecord).delete()
            session.query(ConversationRecord).delete()
            session.commit()


class AgentMessageIdempotencyRepository:
    def __init__(
        self,
        session_factory: SessionFactory,
        *,
        processing_timeout: timedelta = timedelta(minutes=5),
        retention: timedelta = timedelta(hours=24),
    ) -> None:
        self._session_factory = session_factory
        self._processing_timeout = processing_timeout
        self._retention = retention

    def reserve(
        self,
        *,
        conversation_id: str,
        customer_id: str | None,
        idempotency_key: str,
        request_hash: str,
    ) -> AgentMessageReservation:
        now = datetime.now(UTC)
        customer_id_scope = customer_id or "anonymous"
        with self._session_factory() as session:
            record = session.scalar(
                select(AgentMessageIdempotencyRecord).where(
                    AgentMessageIdempotencyRecord.conversation_id == conversation_id,
                    AgentMessageIdempotencyRecord.customer_id_scope == customer_id_scope,
                    AgentMessageIdempotencyRecord.idempotency_key == idempotency_key,
                )
            )
            if record is not None:
                entry = self._to_entry(record)
                if entry.request_hash != request_hash:
                    return AgentMessageReservation("payload_mismatch", entry)
                if entry.status == "completed":
                    return AgentMessageReservation("completed", entry)
                if entry.status == "processing" and now - _ensure_utc(entry.updated_at) <= self._processing_timeout:
                    return AgentMessageReservation("processing", entry)
                if entry.status == "failed" and now - _ensure_utc(entry.updated_at) <= self._processing_timeout:
                    return AgentMessageReservation("failed", entry)
                record.status = "processing"
                record.request_hash = request_hash
                record.trace_id = None
                record.approval_id = None
                record.refund_request_id = None
                record.response_json = None
                record.error_detail = None
                record.updated_at = now
                record.completed_at = None
                record.expires_at = now + self._retention
                session.commit()
                return AgentMessageReservation("reserved", self._to_entry(record))

            record = AgentMessageIdempotencyRecord(
                conversation_id=conversation_id,
                customer_id_scope=customer_id_scope,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                status="processing",
                created_at=now,
                updated_at=now,
                expires_at=now + self._retention,
            )
            session.add(record)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                return self.reserve(
                    conversation_id=conversation_id,
                    customer_id=customer_id,
                    idempotency_key=idempotency_key,
                    request_hash=request_hash,
                )
            return AgentMessageReservation("reserved", self._to_entry(record))

    def complete(
        self,
        *,
        conversation_id: str,
        customer_id: str | None,
        idempotency_key: str,
        response: AgentMessageResponse,
    ) -> None:
        now = datetime.now(UTC)
        customer_id_scope = customer_id or "anonymous"
        refund_request_id = response.refund_request.refund_request_id if response.refund_request is not None else None
        with self._session_factory() as session:
            record = session.scalar(
                select(AgentMessageIdempotencyRecord).where(
                    AgentMessageIdempotencyRecord.conversation_id == conversation_id,
                    AgentMessageIdempotencyRecord.customer_id_scope == customer_id_scope,
                    AgentMessageIdempotencyRecord.idempotency_key == idempotency_key,
                )
            )
            if record is None:
                return
            record.status = "completed"
            record.trace_id = response.trace_id
            record.approval_id = response.approval_id
            record.refund_request_id = refund_request_id
            record.response_json = response.model_dump_json()
            record.updated_at = now
            record.completed_at = now
            session.commit()

    def fail(
        self,
        *,
        conversation_id: str,
        customer_id: str | None,
        idempotency_key: str,
        error_detail: str,
    ) -> None:
        now = datetime.now(UTC)
        customer_id_scope = customer_id or "anonymous"
        with self._session_factory() as session:
            record = session.scalar(
                select(AgentMessageIdempotencyRecord).where(
                    AgentMessageIdempotencyRecord.conversation_id == conversation_id,
                    AgentMessageIdempotencyRecord.customer_id_scope == customer_id_scope,
                    AgentMessageIdempotencyRecord.idempotency_key == idempotency_key,
                )
            )
            if record is None:
                return
            record.status = "failed"
            record.error_detail = error_detail
            record.updated_at = now
            session.commit()

    def clear(self) -> None:
        with self._session_factory() as session:
            session.query(AgentMessageIdempotencyRecord).delete()
            session.commit()

    def _to_entry(self, record: AgentMessageIdempotencyRecord) -> AgentMessageIdempotencyEntry:
        return AgentMessageIdempotencyEntry(
            conversation_id=record.conversation_id,
            customer_id_scope=record.customer_id_scope,
            idempotency_key=record.idempotency_key,
            request_hash=record.request_hash,
            status=record.status,
            trace_id=record.trace_id,
            approval_id=record.approval_id,
            refund_request_id=record.refund_request_id,
            response_json=record.response_json,
            error_detail=record.error_detail,
            created_at=_ensure_utc(record.created_at),
            updated_at=_ensure_utc(record.updated_at),
            completed_at=_ensure_utc(record.completed_at),
            expires_at=_ensure_utc(record.expires_at),
        )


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
        refund_request_id: str | None = None,
    ) -> bool:
        with self._session_factory() as session:
            session.add(
                ControlledExecutionKeyRecord(
                    idempotency_key=idempotency_key,
                    approval_id=approval_id,
                    refund_request_id=refund_request_id,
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


def _ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


class RefundRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def save(self, refund: RefundRecordCreate) -> RefundRecord:
        with self._session_factory() as session:
            record = RefundRecordRow(
                refund_id=refund.refund_id,
                refund_status=refund.refund_status.value,
                order_id=refund.order_id,
                amount=refund.amount,
                currency=refund.currency,
                conversation_id=refund.conversation_id,
                trace_id=refund.trace_id,
                refund_request_id=refund.refund_request_id,
                approval_id=refund.approval_id,
                idempotency_key=refund.idempotency_key,
                tool_name=refund.tool_name,
                provider_refund_id=refund.provider_refund_id,
                failure_reason=refund.failure_reason,
                created_at=refund.created_at,
                updated_at=refund.updated_at,
                executed_at=refund.executed_at,
                failed_at=refund.failed_at,
            )
            session.merge(record)
            session.commit()
        return RefundRecord(**refund.model_dump())

    def get(self, refund_id: str) -> RefundRecord | None:
        with self._session_factory() as session:
            record = session.get(RefundRecordRow, refund_id)
            return self._to_schema(record) if record is not None else None

    def get_by_approval_id(self, approval_id: str) -> RefundRecord | None:
        with self._session_factory() as session:
            record = session.scalar(
                select(RefundRecordRow).where(RefundRecordRow.approval_id == approval_id)
            )
            return self._to_schema(record) if record is not None else None

    def clear(self) -> None:
        with self._session_factory() as session:
            session.query(RefundRecordRow).delete()
            session.commit()

    def _to_schema(self, record: RefundRecordRow) -> RefundRecord:
        return RefundRecord(
            refund_id=record.refund_id,
            refund_status=record.refund_status,
            order_id=record.order_id,
            amount=record.amount,
            currency=record.currency,
            conversation_id=record.conversation_id,
            trace_id=record.trace_id,
            refund_request_id=record.refund_request_id,
            approval_id=record.approval_id,
            idempotency_key=record.idempotency_key,
            tool_name=record.tool_name,
            provider_refund_id=record.provider_refund_id,
            failure_reason=record.failure_reason,
            created_at=_ensure_utc(record.created_at),
            updated_at=_ensure_utc(record.updated_at),
            executed_at=_ensure_utc(record.executed_at),
            failed_at=_ensure_utc(record.failed_at),
        )

    def get_by_request_id(self, refund_request_id: str) -> RefundRecord | None:
        with self._session_factory() as session:
            record = session.scalar(
                select(RefundRecordRow).where(RefundRecordRow.refund_request_id == refund_request_id)
            )
            return self._to_schema(record) if record is not None else None


class RefundRequestRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def save(self, refund_request: RefundRequestCreate | RefundRequest) -> RefundRequest:
        with self._session_factory() as session:
            record = RefundRequestRow(
                refund_request_id=refund_request.refund_request_id,
                refund_status=refund_request.refund_status.value,
                order_id=refund_request.order_id,
                amount=refund_request.amount,
                currency=refund_request.currency,
                conversation_id=refund_request.conversation_id,
                trace_id=refund_request.trace_id,
                approval_id=refund_request.approval_id,
                confirmation_hash=refund_request.confirmation_hash,
                policy_basis_json=json.dumps(refund_request.policy_basis, ensure_ascii=False),
                idempotency_key=refund_request.idempotency_key,
                refund_record_id=refund_request.refund_record_id,
                failure_reason=refund_request.failure_reason,
                created_at=refund_request.created_at,
                updated_at=refund_request.updated_at,
                expires_at=refund_request.expires_at,
                executed_at=refund_request.executed_at,
                failed_at=refund_request.failed_at,
                canceled_at=refund_request.canceled_at,
            )
            session.merge(record)
            session.commit()
        return RefundRequest(**refund_request.model_dump())

    def get(self, refund_request_id: str) -> RefundRequest | None:
        with self._session_factory() as session:
            record = session.get(RefundRequestRow, refund_request_id)
            return self._to_schema(record) if record is not None else None

    def get_by_approval_id(self, approval_id: str) -> RefundRequest | None:
        with self._session_factory() as session:
            record = session.scalar(
                select(RefundRequestRow).where(RefundRequestRow.approval_id == approval_id)
            )
            return self._to_schema(record) if record is not None else None

    def update_status(
        self,
        refund_request_id: str,
        refund_status: RefundStatus,
        *,
        idempotency_key: str | None = None,
        refund_record_id: str | None = None,
        failure_reason: str | None = None,
        executed_at: datetime | None = None,
        failed_at: datetime | None = None,
        canceled_at: datetime | None = None,
    ) -> RefundRequest | None:
        current = self.get(refund_request_id)
        if current is None:
            return None
        updated = current.model_copy(
            update={
                "refund_status": refund_status,
                "idempotency_key": idempotency_key if idempotency_key is not None else current.idempotency_key,
                "refund_record_id": refund_record_id if refund_record_id is not None else current.refund_record_id,
                "failure_reason": failure_reason if failure_reason is not None else current.failure_reason,
                "executed_at": executed_at if executed_at is not None else current.executed_at,
                "failed_at": failed_at if failed_at is not None else current.failed_at,
                "canceled_at": canceled_at if canceled_at is not None else current.canceled_at,
                "updated_at": datetime.now(UTC),
            }
        )
        return self.save(updated)

    def clear(self) -> None:
        with self._session_factory() as session:
            session.query(RefundRequestRow).delete()
            session.commit()

    def _to_schema(self, record: RefundRequestRow) -> RefundRequest:
        return RefundRequest(
            refund_request_id=record.refund_request_id,
            refund_status=record.refund_status,
            order_id=record.order_id,
            amount=record.amount,
            currency=record.currency,
            conversation_id=record.conversation_id,
            trace_id=record.trace_id,
            approval_id=record.approval_id,
            confirmation_hash=record.confirmation_hash,
            policy_basis=json.loads(record.policy_basis_json),
            idempotency_key=record.idempotency_key,
            refund_record_id=record.refund_record_id,
            failure_reason=record.failure_reason,
            created_at=_ensure_utc(record.created_at),
            updated_at=_ensure_utc(record.updated_at),
            expires_at=_ensure_utc(record.expires_at),
            executed_at=_ensure_utc(record.executed_at),
            failed_at=_ensure_utc(record.failed_at),
            canceled_at=_ensure_utc(record.canceled_at),
        )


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
