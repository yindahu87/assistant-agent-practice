from fastapi import APIRouter, HTTPException

from customer_agent.refunds.schemas import RefundConfirmationCreate, RefundExecutionApiResponse, RefundStatusResponse
from customer_agent.refunds.service import RefundConfirmationError, refund_service

router = APIRouter(prefix="/api/refunds", tags=["refunds"])


@router.get("/{refund_id}")
def get_refund(refund_id: str) -> RefundStatusResponse:
    status = refund_service.get_status(refund_id)
    if status is None:
        raise HTTPException(status_code=404, detail="refund_not_found")
    return status


@router.post("/{refund_request_id}/confirm")
def confirm_refund(
    refund_request_id: str,
    payload: RefundConfirmationCreate,
) -> RefundExecutionApiResponse:
    try:
        response = refund_service.confirm(refund_request_id, payload)
    except RefundConfirmationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if response is None:
        raise HTTPException(status_code=404, detail="refund_not_found")
    return response
