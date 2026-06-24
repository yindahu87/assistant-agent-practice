from fastapi import APIRouter

from customer_agent.observability.schemas import ConversationObservabilitySnapshot
from customer_agent.observability.store import observability_store

router = APIRouter(prefix="/api/observability", tags=["observability"])


@router.get("/conversations/{conversation_id}")
def get_conversation_observability(conversation_id: str) -> ConversationObservabilitySnapshot:
    return observability_store.snapshot(conversation_id)