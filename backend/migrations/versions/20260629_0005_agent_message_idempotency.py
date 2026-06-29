from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260629_0005"
down_revision: str | None = "20260629_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_message_idempotency_keys",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("customer_id_scope", sa.String(length=120), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("request_hash", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("trace_id", sa.String(length=80), nullable=True),
        sa.Column("approval_id", sa.String(length=80), nullable=True),
        sa.Column("refund_request_id", sa.String(length=80), nullable=True),
        sa.Column("response_json", sa.Text(), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "conversation_id",
            "customer_id_scope",
            "idempotency_key",
            name="uq_agent_message_idempotency_scope_key",
        ),
    )
    op.create_index(
        "ix_agent_message_idempotency_keys_conversation_id",
        "agent_message_idempotency_keys",
        ["conversation_id"],
    )
    op.create_index(
        "ix_agent_message_idempotency_keys_customer_id_scope",
        "agent_message_idempotency_keys",
        ["customer_id_scope"],
    )
    op.create_index(
        "ix_agent_message_idempotency_keys_idempotency_key",
        "agent_message_idempotency_keys",
        ["idempotency_key"],
    )
    op.create_index(
        "ix_agent_message_idempotency_keys_status",
        "agent_message_idempotency_keys",
        ["status"],
    )
    op.create_index(
        "ix_agent_message_idempotency_keys_trace_id",
        "agent_message_idempotency_keys",
        ["trace_id"],
    )
    op.create_index(
        "ix_agent_message_idempotency_keys_approval_id",
        "agent_message_idempotency_keys",
        ["approval_id"],
    )
    op.create_index(
        "ix_agent_message_idempotency_keys_refund_request_id",
        "agent_message_idempotency_keys",
        ["refund_request_id"],
    )
    op.create_index(
        "ix_agent_message_idempotency_keys_expires_at",
        "agent_message_idempotency_keys",
        ["expires_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_agent_message_idempotency_keys_expires_at", table_name="agent_message_idempotency_keys")
    op.drop_index("ix_agent_message_idempotency_keys_refund_request_id", table_name="agent_message_idempotency_keys")
    op.drop_index("ix_agent_message_idempotency_keys_approval_id", table_name="agent_message_idempotency_keys")
    op.drop_index("ix_agent_message_idempotency_keys_trace_id", table_name="agent_message_idempotency_keys")
    op.drop_index("ix_agent_message_idempotency_keys_status", table_name="agent_message_idempotency_keys")
    op.drop_index("ix_agent_message_idempotency_keys_idempotency_key", table_name="agent_message_idempotency_keys")
    op.drop_index("ix_agent_message_idempotency_keys_customer_id_scope", table_name="agent_message_idempotency_keys")
    op.drop_index("ix_agent_message_idempotency_keys_conversation_id", table_name="agent_message_idempotency_keys")
    op.drop_table("agent_message_idempotency_keys")
