from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260627_0003"
down_revision: str | None = "20260627_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "refund_requests",
        sa.Column("refund_request_id", sa.String(length=80), primary_key=True),
        sa.Column("refund_status", sa.String(length=80), nullable=False),
        sa.Column("order_id", sa.String(length=120), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=12), nullable=False),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("trace_id", sa.String(length=80), nullable=False),
        sa.Column("approval_id", sa.String(length=80), nullable=True),
        sa.Column("confirmation_hash", sa.String(length=120), nullable=False),
        sa.Column("policy_basis_json", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=180), nullable=True),
        sa.Column("refund_record_id", sa.String(length=80), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_refund_requests_refund_status", "refund_requests", ["refund_status"])
    op.create_index("ix_refund_requests_order_id", "refund_requests", ["order_id"])
    op.create_index("ix_refund_requests_conversation_id", "refund_requests", ["conversation_id"])
    op.create_index("ix_refund_requests_trace_id", "refund_requests", ["trace_id"])
    op.create_index("ix_refund_requests_approval_id", "refund_requests", ["approval_id"], unique=True)
    op.create_index("ix_refund_requests_idempotency_key", "refund_requests", ["idempotency_key"], unique=True)
    op.create_index("ix_refund_requests_refund_record_id", "refund_requests", ["refund_record_id"], unique=True)

    op.add_column("refund_records", sa.Column("refund_request_id", sa.String(length=80), nullable=True))
    op.create_index("ix_refund_records_refund_request_id", "refund_records", ["refund_request_id"], unique=True)

    op.add_column("controlled_execution_keys", sa.Column("refund_request_id", sa.String(length=80), nullable=True))
    op.create_index("ix_controlled_execution_keys_refund_request_id", "controlled_execution_keys", ["refund_request_id"])


def downgrade() -> None:
    op.drop_index("ix_controlled_execution_keys_refund_request_id", table_name="controlled_execution_keys")
    op.drop_column("controlled_execution_keys", "refund_request_id")

    op.drop_index("ix_refund_records_refund_request_id", table_name="refund_records")
    op.drop_column("refund_records", "refund_request_id")

    op.drop_index("ix_refund_requests_refund_record_id", table_name="refund_requests")
    op.drop_index("ix_refund_requests_idempotency_key", table_name="refund_requests")
    op.drop_index("ix_refund_requests_approval_id", table_name="refund_requests")
    op.drop_index("ix_refund_requests_trace_id", table_name="refund_requests")
    op.drop_index("ix_refund_requests_conversation_id", table_name="refund_requests")
    op.drop_index("ix_refund_requests_order_id", table_name="refund_requests")
    op.drop_index("ix_refund_requests_refund_status", table_name="refund_requests")
    op.drop_table("refund_requests")
