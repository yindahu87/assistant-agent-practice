from fastapi import APIRouter, HTTPException

from customer_agent.approval.execution import approval_execution_service
from customer_agent.approval.schemas import ApprovalDecisionCreate, ApprovalRequest, ControlledToolExecutionResponse
from customer_agent.approval.service import approval_service
from customer_agent.domain.enums import ApprovalStatus
from customer_agent.observability.store import observability_store

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


@router.get("/{approval_id}")
def get_approval(approval_id: str) -> ApprovalRequest:
    approval = approval_service.get(approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="approval_not_found")
    return approval


@router.post("/{approval_id}/approve")
def approve_approval(approval_id: str, payload: ApprovalDecisionCreate) -> ApprovalRequest:
    approval = approval_service.approve(approval_id, payload)
    if approval is None:
        raise HTTPException(status_code=404, detail="approval_not_found")
    observability_store.record_approval_decision(approval)
    return approval


@router.post("/{approval_id}/reject")
def reject_approval(approval_id: str, payload: ApprovalDecisionCreate) -> ApprovalRequest:
    approval = approval_service.reject(approval_id, payload)
    if approval is None:
        raise HTTPException(status_code=404, detail="approval_not_found")
    observability_store.record_approval_decision(approval)
    return approval

@router.post("/{approval_id}/execute")
def execute_approved_action(approval_id: str) -> ControlledToolExecutionResponse:
    approval = approval_service.get(approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="approval_not_found")
    if approval.approval_status != ApprovalStatus.APPROVAL_APPROVED:
        raise HTTPException(status_code=409, detail="approval_not_approved")
    execution = approval_execution_service.execute(approval)
    observability_store.record_execution(approval.conversation_id, execution)
    return execution
