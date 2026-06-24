from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentMessageRequest(BaseModel):
    conversation_id: str
    message: str = Field(min_length=1, max_length=2000)
    customer_id: str | None = None


class TraceStep(BaseModel):
    name: str
    status: str
    detail: str


class AuditEventSummary(BaseModel):
    action: str
    actor: Literal["agent", "system", "tool"]
    detail: str


class AgentMessageResponse(BaseModel):
    conversation_id: str
    reply: str
    intent: str
    risk: Literal["low", "medium", "high"]
    amount: float | None
    order_id: str | None = None
    tool_results: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool
    approval_status: str
    tool_status: Literal["ready_to_execute", "blocked", "read_only"]
    audit_event: AuditEventSummary
    trace_steps: list[TraceStep]