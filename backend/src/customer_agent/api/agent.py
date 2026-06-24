from fastapi import APIRouter

from customer_agent.orchestrator.mock_agent import simulate_agent_message
from customer_agent.orchestrator.schemas import AgentMessageRequest, AgentMessageResponse
from customer_agent.observability.store import observability_store

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/message")
def post_agent_message(payload: AgentMessageRequest) -> AgentMessageResponse:
    response = simulate_agent_message(payload)
    observability_store.record_agent_response(response)
    return response