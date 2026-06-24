from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from customer_agent.domain.enums import ApprovalStatus
from customer_agent.domain.ids import new_id


class ApprovalRequestCreate(BaseModel):
    trace_id: str
    conversation_id: str
    action: str
    resource_type: str
    resource_id: str
    tool_name: str
    args_masked: dict[str, Any]
    policy_basis: list[str]
    recommendation: str


class ApprovalDecisionCreate(BaseModel):
    approver_id: str
    comment: str = ""


class ApprovalRequest(BaseModel):
    approval_id: str = Field(default_factory=lambda: new_id("approval"))
    trace_id: str
    conversation_id: str
    action: str
    resource_type: str
    resource_id: str
    tool_name: str
    args_masked: dict[str, Any]
    policy_basis: list[str]
    recommendation: str
    approval_status: ApprovalStatus = ApprovalStatus.APPROVAL_PENDING
    approver_id: str | None = None
    decision_comment: str | None = None
    decided_at: datetime | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime = Field(default_factory=lambda: datetime.now(UTC) + timedelta(hours=24))