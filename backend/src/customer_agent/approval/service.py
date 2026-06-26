from datetime import UTC, datetime

from customer_agent.approval.schemas import ApprovalDecisionCreate, ApprovalRequest, ApprovalRequestCreate
from customer_agent.core.database import SessionLocal, initialize_database
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.persistence.repositories import ApprovalRepository


class ApprovalService:
    def __init__(self, repository: ApprovalRepository | None = None) -> None:
        self._repository = repository or ApprovalRepository(SessionLocal)

    def create(self, payload: ApprovalRequestCreate) -> ApprovalRequest:
        request = ApprovalRequest(**payload.model_dump())
        return self._repository.save(request)

    def get(self, approval_id: str) -> ApprovalRequest | None:
        return self._repository.get(approval_id)

    def approve(self, approval_id: str, decision: ApprovalDecisionCreate) -> ApprovalRequest | None:
        return self._decide(approval_id, decision, ApprovalStatus.APPROVAL_APPROVED)

    def reject(self, approval_id: str, decision: ApprovalDecisionCreate) -> ApprovalRequest | None:
        return self._decide(approval_id, decision, ApprovalStatus.APPROVAL_REJECTED)

    def clear(self) -> None:
        self._repository.clear()

    def _decide(
        self,
        approval_id: str,
        decision: ApprovalDecisionCreate,
        status: ApprovalStatus,
    ) -> ApprovalRequest | None:
        current = self._repository.get(approval_id)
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
        return self._repository.save(updated)


initialize_database()
approval_service = ApprovalService()
