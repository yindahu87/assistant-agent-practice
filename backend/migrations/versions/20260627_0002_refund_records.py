from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260627_0002"
down_revision: str | None = "20260626_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "refund_records",
        sa.Column("refund_id", sa.String(length=80), primary_key=True),
        sa.Column("refund_status", sa.String(length=80), nullable=False),
        sa.Column("order_id", sa.String(length=120), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=12), nullable=False),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("trace_id", sa.String(length=80), nullable=False),
        sa.Column("approval_id", sa.String(length=80), nullable=True),
        sa.Column("idempotency_key", sa.String(length=180), nullable=True),
        sa.Column("tool_name", sa.String(length=120), nullable=False),
        sa.Column("provider_refund_id", sa.String(length=120), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_refund_records_refund_status", "refund_records", ["refund_status"])
    op.create_index("ix_refund_records_order_id", "refund_records", ["order_id"])
    op.create_index("ix_refund_records_conversation_id", "refund_records", ["conversation_id"])
    op.create_index("ix_refund_records_trace_id", "refund_records", ["trace_id"])
    op.create_index(
        "ix_refund_records_approval_id",
        "refund_records",
        ["approval_id"],
        unique=True,
    )
    op.create_index(
        "ix_refund_records_idempotency_key",
        "refund_records",
        ["idempotency_key"],
        unique=True,
    )
    op.create_index(
        "ix_refund_records_order_id_created_at",
        "refund_records",
        ["order_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_refund_records_order_id_created_at", table_name="refund_records")
    op.drop_index("ix_refund_records_idempotency_key", table_name="refund_records")
    op.drop_index("ix_refund_records_approval_id", table_name="refund_records")
    op.drop_index("ix_refund_records_trace_id", table_name="refund_records")
    op.drop_index("ix_refund_records_conversation_id", table_name="refund_records")
    op.drop_index("ix_refund_records_order_id", table_name="refund_records")
    op.drop_index("ix_refund_records_refund_status", table_name="refund_records")
    op.drop_table("refund_records")
