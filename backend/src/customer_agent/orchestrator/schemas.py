from typing import Any, Literal

from pydantic import BaseModel, Field

from customer_agent.guardrails.schemas import InputGuardrailResult, OutputGuardrailResult
from customer_agent.refunds.schemas import RefundRequestSummary


class AgentMessageRequest(BaseModel):
    conversation_id: str
    client_message_id: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=2000)
    customer_id: str | None = None


class TraceStep(BaseModel):
    name: str
    status: str
    detail: str


class ToolCallSummary(BaseModel):
    tool_name: str
    status: str
    args_masked: dict[str, Any]
    result_preview: dict[str, Any]


class AuditEventSummary(BaseModel):
    action: str
    actor: Literal["agent", "system", "tool"]
    detail: str
    resource_type: str | None = None
    resource_id: str | None = None


class AgentMessageResponse(BaseModel):
    conversation_id: str
    trace_id: str
    reply: str
    intent: str
    risk: Literal["low", "medium", "high"]
    amount: float | None
    order_id: str | None = None
    tool_results: dict[str, Any] = Field(default_factory=dict)
    tool_calls: list[ToolCallSummary] = Field(default_factory=list)
    input_guardrail: InputGuardrailResult = Field(default_factory=InputGuardrailResult)
    output_guardrail: OutputGuardrailResult = Field(default_factory=OutputGuardrailResult)
    requires_approval: bool
    approval_status: str
    approval_id: str | None = None
    refund_request: RefundRequestSummary | None = None
    tool_status: Literal["ready_to_execute", "blocked", "read_only"]
    audit_event: AuditEventSummary
    audit_events: list[AuditEventSummary] = Field(default_factory=list)
    trace_steps: list[TraceStep]
