from datetime import UTC, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_serializer

from customer_agent.domain.enums import RefundStatus


class RefundRecordCreate(BaseModel):
    refund_id: str
    refund_status: RefundStatus
    order_id: str
    amount: Decimal
    currency: str = "CNY"
    conversation_id: str
    trace_id: str
    refund_request_id: str | None = None
    approval_id: str | None = None
    idempotency_key: str | None = None
    tool_name: str = "execute_refund"
    provider_refund_id: str | None = None
    failure_reason: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    executed_at: datetime | None = None
    failed_at: datetime | None = None


class RefundRecord(RefundRecordCreate):
    pass


class RefundRecordResponse(RefundRecord):
    @field_serializer("amount")
    def serialize_amount(self, amount: Decimal) -> float:
        return float(amount)


class RefundRequestCreate(BaseModel):
    refund_request_id: str
    refund_status: RefundStatus
    order_id: str
    amount: Decimal
    currency: str = "CNY"
    conversation_id: str
    trace_id: str
    approval_id: str | None = None
    confirmation_hash: str
    policy_basis: list[str] = Field(default_factory=list)
    idempotency_key: str | None = None
    refund_record_id: str | None = None
    failure_reason: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime
    executed_at: datetime | None = None
    failed_at: datetime | None = None
    canceled_at: datetime | None = None


class RefundRequest(RefundRequestCreate):
    pass


class RefundRequestSummary(BaseModel):
    refund_request_id: str
    refund_status: RefundStatus
    order_id: str
    amount: Decimal
    currency: str = "CNY"
    expires_at: datetime
    confirmation_hash: str | None = None
    policy_basis: list[str] = Field(default_factory=list)

    @field_serializer("amount")
    def serialize_amount(self, amount: Decimal) -> float:
        return float(amount)


class RefundConfirmationCreate(BaseModel):
    conversation_id: str
    confirmation_hash: str


class RefundExecutionApiResponse(BaseModel):
    refund_request_id: str
    refund_status: RefundStatus
    execution_status: str
    block_reason: str | None = None
    refund_record_id: str | None = None
    idempotency_key: str | None = None


class RefundStatusResponse(BaseModel):
    refund_request_id: str | None = None
    refund_id: str | None = None
    refund_status: RefundStatus
    order_id: str
    amount: Decimal
    currency: str = "CNY"
    conversation_id: str
    trace_id: str
    approval_id: str | None = None
    approval_status: str
    confirmation_hash: str | None = None
    refund_record_id: str | None = None
    idempotency_key: str | None = None
    tool_name: str = "execute_refund"
    provider_refund_id: str | None = None
    failure_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None = None
    executed_at: datetime | None = None
    failed_at: datetime | None = None
    canceled_at: datetime | None = None

    @field_serializer("amount")
    def serialize_amount(self, amount: Decimal) -> float:
        return float(amount)
