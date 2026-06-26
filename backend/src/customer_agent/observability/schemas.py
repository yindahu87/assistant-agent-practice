from typing import Literal

from pydantic import BaseModel, Field


class ObservabilityAuditEvent(BaseModel):
    action: str
    actor: Literal["agent", "system", "tool", "approver"]
    detail: str
    trace_id: str
    resource_type: str | None = None
    resource_id: str | None = None


class ObservabilityTraceStep(BaseModel):
    name: str
    status: str
    detail: str


class ConversationObservabilitySnapshot(BaseModel):
    conversation_id: str
    trace_id: str | None = None
    trace_steps: list[ObservabilityTraceStep] = Field(default_factory=list)
    audit_events: list[ObservabilityAuditEvent] = Field(default_factory=list)
    metrics: dict[str, int | float] = Field(default_factory=dict)
