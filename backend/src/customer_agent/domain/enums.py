from enum import StrEnum


class Intent(StrEnum):
    REFUND_REQUEST = "refund_request"
    ORDER_QUERY = "order_query"
    LOGISTICS_TRACKING = "logistics_tracking"
    COMPLAINT = "complaint"
    UNKNOWN = "unknown"


class ToolRiskLevel(StrEnum):
    READ = "read"
    LOW = "low"
    HIGH = "high"
    FORBIDDEN = "forbidden"


class ApprovalStatus(StrEnum):
    APPROVAL_NOT_REQUIRED = "approval_not_required"
    APPROVAL_REQUIRED = "approval_required"
    APPROVAL_PENDING = "approval_pending"
    APPROVAL_APPROVED = "approval_approved"
    APPROVAL_REJECTED = "approval_rejected"
    APPROVAL_EXPIRED = "approval_expired"
    APPROVAL_SCOPE_MISMATCH = "approval_scope_mismatch"


class RefundStatus(StrEnum):
    WAITING_USER_CONFIRMATION = "waiting_user_confirmation"
    WAITING_APPROVAL = "waiting_approval"
    READY_TO_EXECUTE = "ready_to_execute"
    APPROVAL_PENDING = "approval_pending"
    APPROVAL_REJECTED = "approval_rejected"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELED = "canceled"
    EXPIRED = "expired"


class MemorySourceType(StrEnum):
    USER_INPUT = "user_input"
    TOOL_RESULT = "tool_result"
    AGENT_INFERENCE = "agent_inference"
    HUMAN_APPROVAL = "human_approval"
    POLICY_SOURCE = "policy_source"


class MemoryScope(StrEnum):
    EPHEMERAL = "ephemeral"
    SESSION = "session"
    CASE = "case"
    LONG_TERM = "long_term"
