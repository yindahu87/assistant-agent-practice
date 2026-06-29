import hashlib
import json

from fastapi import APIRouter, HTTPException

from customer_agent.cases.service import record_case_agent_turn
from customer_agent.core.database import SessionLocal
from customer_agent.orchestrator.mock_agent import simulate_agent_message
from customer_agent.orchestrator.schemas import AgentMessageRequest, AgentMessageResponse
from customer_agent.observability.store import observability_store
from customer_agent.persistence.repositories import AgentMessageIdempotencyRepository

router = APIRouter(prefix="/api/agent", tags=["agent"])
idempotency_repository = AgentMessageIdempotencyRepository(SessionLocal)


def _request_hash(payload: AgentMessageRequest) -> str:
    request_digest = {
        "conversation_id": payload.conversation_id,
        "customer_id": payload.customer_id,
        "message": payload.message.strip(),
    }
    encoded = json.dumps(request_digest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


@router.post("/message")
def post_agent_message(payload: AgentMessageRequest) -> AgentMessageResponse:
    reservation = idempotency_repository.reserve(
        conversation_id=payload.conversation_id,
        customer_id=payload.customer_id,
        idempotency_key=payload.client_message_id,
        request_hash=_request_hash(payload),
    )
    if reservation.state == "payload_mismatch":
        raise HTTPException(status_code=409, detail="idempotency_payload_mismatch")
    if reservation.state == "processing":
        raise HTTPException(status_code=409, detail="idempotency_processing")
    if reservation.state == "completed" and reservation.entry is not None and reservation.entry.response_json is not None:
        return AgentMessageResponse.model_validate_json(reservation.entry.response_json)
    if reservation.state == "failed":
        raise HTTPException(status_code=409, detail="idempotency_previous_failed")

    try:
        response = simulate_agent_message(payload)
        observability_store.record_agent_response(response)
        record_case_agent_turn(payload.conversation_id, payload.message, response)
        idempotency_repository.complete(
            conversation_id=payload.conversation_id,
            customer_id=payload.customer_id,
            idempotency_key=payload.client_message_id,
            response=response,
        )
        return response
    except Exception as exc:
        idempotency_repository.fail(
            conversation_id=payload.conversation_id,
            customer_id=payload.customer_id,
            idempotency_key=payload.client_message_id,
            error_detail=exc.__class__.__name__,
        )
        raise
