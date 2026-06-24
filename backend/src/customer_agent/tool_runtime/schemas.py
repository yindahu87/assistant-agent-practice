from typing import Any

from pydantic import BaseModel, Field

from customer_agent.domain.enums import ApprovalStatus, Intent


class ToolCallRequest(BaseModel):
    trace_id: str
    intent: Intent
    tool_name: str
    args: dict[str, Any]
    allowed_tools: set[str] = Field(default_factory=set)
    user_confirmed: bool = False
    approval_status: ApprovalStatus = ApprovalStatus.APPROVAL_NOT_REQUIRED
    idempotency_key: str | None = None


class ToolCallResult(BaseModel):
    status: str
    tool_name: str
    block_reason: str | None = None
    audit_required: bool = True
    result: Any | None = None