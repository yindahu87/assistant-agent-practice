from datetime import UTC, datetime

from customer_agent.approval.schemas import ApprovalDecisionCreate, ApprovalRequest, ApprovalRequestCreate
from customer_agent.domain.enums import ApprovalStatus


class ApprovalService:
    def __init__(self) -> None:
        self._requests: dict[str, ApprovalRequest] = {}

    def create(self, payload: ApprovalRequestCreate) -> ApprovalRequest:
        request = ApprovalRequest(**payload.model_dump())
        self._requests[request.approval_id] = request
        return request

    def get(self, approval_id: str) -> ApprovalRequest | None:
        return self._requests.get(approval_id)

    def approve(self, approval_id: str, decision: ApprovalDecisionCreate) -> ApprovalRequest | None:
        return self._decide(approval_id, decision, ApprovalStatus.APPROVAL_APPROVED)

    def reject(self, approval_id: str, decision: ApprovalDecisionCreate) -> ApprovalRequest | None:
        return self._decide(approval_id, decision, ApprovalStatus.APPROVAL_REJECTED)

    def _decide(
        self,
        approval_id: str,
        decision: ApprovalDecisionCreate,
        status: ApprovalStatus,
    ) -> ApprovalRequest | None:
        current = self._requests.get(approval_id)
        if current is None:
            return None
        updated = current.model_copy(
            update={
                "approval_status": status,
                "approver_id": decision.approver_id,
                "decision_comment": decision.comment,
                "decided_at": datetime.now(UTC),
            }
        )
        self._requests[approval_id] = updated
        return updated


approval_service = ApprovalService()