from fastapi import APIRouter, HTTPException

from customer_agent.cases.schemas import CaseQueueResponse, CaseSnapshotResponse
from customer_agent.cases.service import build_case_snapshot, get_case, list_cases

router = APIRouter(prefix="/api/cases", tags=["cases"])


@router.get("")
def get_cases() -> CaseQueueResponse:
    return list_cases()


@router.get("/{case_id}")
def get_case_snapshot(case_id: str) -> CaseSnapshotResponse:
    item = get_case(case_id)
    if item is None:
        raise HTTPException(status_code=404, detail="case_not_found")
    return build_case_snapshot(item)