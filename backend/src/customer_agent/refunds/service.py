import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from customer_agent.approval.schemas import ControlledToolAuditEvent, ControlledToolExecutionResponse
from customer_agent.core.database import SessionLocal
from customer_agent.domain.enums import ApprovalStatus, Intent, RefundStatus
from customer_agent.domain.ids import new_id
from customer_agent.observability.schemas import ObservabilityAuditEvent
from customer_agent.observability.store import observability_store
from customer_agent.persistence.repositories import (
    ApprovalRepository,
    ExecutionRepository,
    RefundRepository,
    RefundRequestRepository,
)
from customer_agent.refunds.schemas import (
    RefundConfirmationCreate,
    RefundExecutionApiResponse,
    RefundRecord,
    RefundRecordCreate,
    RefundRequest,
    RefundRequestCreate,
    RefundStatusResponse,
)
from customer_agent.tool_runtime.runtime import ToolRuntime
from customer_agent.tool_runtime.schemas import ToolCallRequest
from customer_agent.tools.write_tools import build_write_tool_registry


class RefundService:
    def __init__(
        self,
        repository: RefundRepository | None = None,
        request_repository: RefundRequestRepository | None = None,
        approval_repository: ApprovalRepository | None = None,
        execution_repository: ExecutionRepository | None = None,
    ) -> None:
        self._repository = repository or RefundRepository(SessionLocal)
        self._request_repository = request_repository or RefundRequestRepository(SessionLocal)
        self._approval_repository = approval_repository or ApprovalRepository(SessionLocal)
        self._execution_repository = execution_repository or ExecutionRepository(SessionLocal)

    def get(self, refund_id: str) -> RefundRecord | None:
        return self._repository.get(refund_id)

    def create_request(
        self,
        *,
        order_id: str,
        amount: Decimal,
        conversation_id: str,
        trace_id: str,
        refund_status: RefundStatus,
        policy_basis: list[str],
        approval_id: str | None = None,
    ) -> RefundRequest:
        expires_at = datetime.now(UTC) + timedelta(hours=24)
        refund_request_id = new_id("refund_req")
        confirmation_hash = build_confirmation_hash(
            refund_request_id=refund_request_id,
            order_id=order_id,
            amount=amount,
            currency="CNY",
            policy_basis=policy_basis,
            expires_at=expires_at,
        )
        return self._request_repository.save(
            RefundRequestCreate(
                refund_request_id=refund_request_id,
                refund_status=refund_status,
                order_id=order_id,
                amount=amount,
                currency="CNY",
                conversation_id=conversation_id,
                trace_id=trace_id,
                approval_id=approval_id,
                confirmation_hash=confirmation_hash,
                policy_basis=policy_basis,
                expires_at=expires_at,
            )
        )

    def attach_approval(self, refund_request_id: str, approval_id: str) -> RefundRequest | None:
        current = self._request_repository.get(refund_request_id)
        if current is None:
            return None
        return self._request_repository.save(current.model_copy(update={"approval_id": approval_id, "updated_at": datetime.now(UTC)}))

    def get_request(self, refund_request_id: str) -> RefundRequest | None:
        return self._request_repository.get(refund_request_id)

    def get_request_by_approval_id(self, approval_id: str) -> RefundRequest | None:
        return self._request_repository.get_by_approval_id(approval_id)

    def get_status(self, refund_id_or_request_id: str) -> RefundStatusResponse | None:
        request = self._request_repository.get(refund_id_or_request_id)
        if request is not None:
            record = self._repository.get_by_request_id(request.refund_request_id)
            approval_status = "approval_not_required"
            if request.approval_id is not None:
                approval = self._approval_repository.get(request.approval_id)
                approval_status = approval.approval_status.value if approval is not None else "approval_not_found"
            return RefundStatusResponse(
                refund_request_id=request.refund_request_id,
                refund_id=record.refund_id if record is not None else None,
                refund_status=request.refund_status,
                order_id=request.order_id,
                amount=request.amount,
                currency=request.currency,
                conversation_id=request.conversation_id,
                trace_id=request.trace_id,
                approval_id=request.approval_id,
                approval_status=approval_status,
                confirmation_hash=(
                    request.confirmation_hash
                    if request.refund_status == RefundStatus.WAITING_USER_CONFIRMATION
                    else None
                ),
                refund_record_id=request.refund_record_id,
                idempotency_key=request.idempotency_key,
                provider_refund_id=record.provider_refund_id if record is not None else None,
                failure_reason=request.failure_reason,
                created_at=request.created_at,
                updated_at=request.updated_at,
                expires_at=request.expires_at,
                executed_at=request.executed_at,
                failed_at=request.failed_at,
                canceled_at=request.canceled_at,
            )

        record = self._repository.get(refund_id_or_request_id)
        if record is None:
            return None
        return RefundStatusResponse(
            refund_request_id=record.refund_request_id,
            refund_id=record.refund_id,
            refund_status=record.refund_status,
            order_id=record.order_id,
            amount=record.amount,
            currency=record.currency,
            conversation_id=record.conversation_id,
            trace_id=record.trace_id,
            approval_id=record.approval_id,
            approval_status="approval_not_required" if record.approval_id is None else "approval_approved",
            confirmation_hash=None,
            refund_record_id=record.refund_id,
            idempotency_key=record.idempotency_key,
            provider_refund_id=record.provider_refund_id,
            failure_reason=record.failure_reason,
            created_at=record.created_at,
            updated_at=record.updated_at,
            executed_at=record.executed_at,
            failed_at=record.failed_at,
        )

    def confirm(self, refund_request_id: str, payload: RefundConfirmationCreate) -> RefundExecutionApiResponse | None:
        request = self._request_repository.get(refund_request_id)
        if request is None:
            return None
        if request.conversation_id != payload.conversation_id:
            self._record_blocked_audit(request, "confirmation_scope_mismatch")
            raise RefundConfirmationError("confirmation_scope_mismatch")
        if request.confirmation_hash != payload.confirmation_hash:
            self._record_blocked_audit(request, "confirmation_hash_mismatch")
            raise RefundConfirmationError("confirmation_hash_mismatch")
        if datetime.now(UTC) > request.expires_at:
            self._request_repository.update_status(refund_request_id, RefundStatus.EXPIRED)
            self._record_blocked_audit(request, "confirmation_expired")
            raise RefundConfirmationError("confirmation_expired")
        if request.refund_status not in {RefundStatus.WAITING_USER_CONFIRMATION, RefundStatus.SUCCEEDED}:
            self._record_blocked_audit(request, "refund_not_waiting_confirmation")
            raise RefundConfirmationError("refund_not_waiting_confirmation")

        if request.refund_status == RefundStatus.WAITING_USER_CONFIRMATION:
            self._request_repository.update_status(refund_request_id, RefundStatus.READY_TO_EXECUTE)
        execution = self.execute_request(refund_request_id)
        updated = self._request_repository.get(refund_request_id)
        return RefundExecutionApiResponse(
            refund_request_id=refund_request_id,
            refund_status=updated.refund_status if updated is not None else request.refund_status,
            execution_status=execution.status,
            block_reason=execution.block_reason,
            refund_record_id=updated.refund_record_id if updated is not None else None,
            idempotency_key=execution.idempotency_key,
        )

    def mark_approval_ready(self, approval_id: str) -> None:
        request = self._request_repository.get_by_approval_id(approval_id)
        if request is not None and request.refund_status == RefundStatus.WAITING_APPROVAL:
            self._request_repository.update_status(request.refund_request_id, RefundStatus.READY_TO_EXECUTE)

    def mark_approval_rejected(self, approval_id: str) -> None:
        request = self._request_repository.get_by_approval_id(approval_id)
        if request is not None:
            self._request_repository.update_status(request.refund_request_id, RefundStatus.APPROVAL_REJECTED)

    def execute_request(self, refund_request_id: str) -> ControlledToolExecutionResponse:
        request = self._request_repository.get(refund_request_id)
        if request is None:
            raise RefundExecutionError("refund_request_not_found")

        idempotency_key = f"execute_refund:{refund_request_id}"
        if request.refund_status not in {RefundStatus.READY_TO_EXECUTE, RefundStatus.SUCCEEDED}:
            reason = (
                "user_confirmation_required"
                if request.refund_status == RefundStatus.WAITING_USER_CONFIRMATION
                else "refund_request_not_ready_to_execute"
            )
            return self._blocked(request, idempotency_key, reason)
        reserved = self._execution_repository.reserve_idempotency_key(
            idempotency_key=idempotency_key,
            approval_id=request.approval_id or refund_request_id,
            refund_request_id=refund_request_id,
            tool_name="execute_refund",
            trace_id=request.trace_id,
        )
        if not reserved:
            return self._blocked(request, idempotency_key, "idempotency_key_reused")

        self._request_repository.update_status(
            refund_request_id,
            RefundStatus.EXECUTING,
            idempotency_key=idempotency_key,
        )
        result = ToolRuntime(build_write_tool_registry()).run(
            ToolCallRequest(
                trace_id=request.trace_id,
                intent=Intent.REFUND_REQUEST,
                tool_name="execute_refund",
                args={"order_id": request.order_id, "amount": float(request.amount)},
                allowed_tools={"execute_refund"},
                approval_status=ApprovalStatus.APPROVAL_APPROVED,
                idempotency_key=idempotency_key,
            )
        )
        if result.status != "success":
            self._request_repository.update_status(
                refund_request_id,
                RefundStatus.FAILED,
                failure_reason=result.block_reason or "tool_blocked",
                failed_at=datetime.now(UTC),
            )
            return self._blocked(request, idempotency_key, result.block_reason or "tool_blocked")

        refund_result = result.result or {}
        executed_at = datetime.fromisoformat(str(refund_result["executed_at"]))
        refund_record = self._repository.save(
            RefundRecordCreate(
                refund_id=str(refund_result["refund_id"]),
                refund_status=RefundStatus.SUCCEEDED,
                order_id=str(refund_result["order_id"]),
                amount=Decimal(str(refund_result["amount"])),
                currency="CNY",
                conversation_id=request.conversation_id,
                trace_id=request.trace_id,
                refund_request_id=refund_request_id,
                approval_id=request.approval_id,
                idempotency_key=idempotency_key,
                tool_name="execute_refund",
                executed_at=executed_at,
            )
        )
        self._request_repository.update_status(
            refund_request_id,
            RefundStatus.SUCCEEDED,
            idempotency_key=idempotency_key,
            refund_record_id=refund_record.refund_id,
            executed_at=executed_at,
        )
        result_payload = dict(refund_result)
        result_payload["refund_request_id"] = refund_request_id
        execution = ControlledToolExecutionResponse(
            approval_id=request.approval_id or refund_request_id,
            trace_id=request.trace_id,
            tool_name="execute_refund",
            status="success",
            result=result_payload,
            idempotency_key=idempotency_key,
            audit_event=ControlledToolAuditEvent(
                action="refund.executed",
                actor="tool",
                detail="controlled execution completed",
                resource_type="order",
                resource_id=request.order_id,
            ),
        )
        observability_store.record_audit_event(
            request.conversation_id,
            ObservabilityAuditEvent(
                action="refund.executed",
                actor="tool",
                detail=f"refund_request_id={refund_request_id}",
                trace_id=request.trace_id,
                resource_type="order",
                resource_id=request.order_id,
            ),
        )
        return execution

    def _blocked(self, request: RefundRequest, idempotency_key: str, reason: str) -> ControlledToolExecutionResponse:
        self._record_blocked_audit(request, reason)
        return ControlledToolExecutionResponse(
            approval_id=request.approval_id or request.refund_request_id,
            trace_id=request.trace_id,
            tool_name="execute_refund",
            status="blocked",
            block_reason=reason,
            idempotency_key=idempotency_key,
            audit_event=ControlledToolAuditEvent(
                action="refund.blocked",
                actor="tool",
                detail=reason,
                resource_type="order",
                resource_id=request.order_id,
            ),
        )

    def _record_blocked_audit(self, request: RefundRequest, reason: str) -> None:
        observability_store.record_audit_event(
            request.conversation_id,
            ObservabilityAuditEvent(
                action="refund.blocked",
                actor="tool",
                detail=f"refund_request_id={request.refund_request_id}; reason={reason}",
                trace_id=request.trace_id,
                resource_type="order",
                resource_id=request.order_id,
            ),
        )


class RefundConfirmationError(RuntimeError):
    pass


class RefundExecutionError(RuntimeError):
    pass


def build_confirmation_hash(
    *,
    refund_request_id: str,
    order_id: str,
    amount: Decimal,
    currency: str,
    policy_basis: list[str],
    expires_at: datetime,
) -> str:
    payload = {
        "refund_request_id": refund_request_id,
        "order_id": order_id,
        "amount": str(amount),
        "currency": currency,
        "policy_basis": policy_basis,
        "expires_at": expires_at.isoformat(),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


refund_service = RefundService()
