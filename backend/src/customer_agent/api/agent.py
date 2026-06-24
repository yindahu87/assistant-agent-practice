from fastapi import APIRouter

from customer_agent.orchestrator.mock_agent import simulate_agent_message
from customer_agent.orchestrator.schemas import AgentMessageRequest, AgentMessageResponse

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/message")
def post_agent_message(payload: AgentMessageRequest) -> AgentMessageResponse:
    return simulate_agent_message(payload)