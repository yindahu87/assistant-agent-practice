from typing import Literal

from pydantic import BaseModel, Field

from customer_agent.observability.schemas import ConversationObservabilitySnapshot
from customer_agent.orchestrator.schemas import AgentMessageResponse


class CaseSummary(BaseModel):
    case_id: str
    customer: str
    member_level: str
    intent: str
    status: str
    risk: Literal["low", "medium", "high"]
    amount: float
    order_id: str
    paid_at: str
    logistics: str
    summary: str
    route: str
    decision: str
    tags: list[str] = Field(default_factory=list)


class CaseQueueResponse(BaseModel):
    cases: list[CaseSummary]


class CaseMessage(BaseModel):
    id: str
    role: Literal["客户", "Agent", "系统"]
    text: str


class CaseSnapshotResponse(BaseModel):
    case: CaseSummary
    messages: list[CaseMessage]
    last_turn: AgentMessageResponse
    observability: ConversationObservabilitySnapshot