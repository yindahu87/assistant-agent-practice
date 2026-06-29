from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260629_0004"
down_revision: str | None = "20260627_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("conversation_id", sa.String(length=80), primary_key=True),
        sa.Column("case_id", sa.String(length=80), nullable=False),
        sa.Column("last_trace_id", sa.String(length=80), nullable=True),
        sa.Column("last_agent_response_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_conversations_case_id", "conversations", ["case_id"])
    op.create_index("ix_conversations_last_trace_id", "conversations", ["last_trace_id"])

    op.create_table(
        "conversation_messages",
        sa.Column("message_id", sa.String(length=80), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.String(length=80),
            sa.ForeignKey("conversations.conversation_id"),
            nullable=False,
        ),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("trace_id", sa.String(length=80), nullable=True),
        sa.Column("approval_id", sa.String(length=80), nullable=True),
        sa.Column("refund_request_id", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "conversation_id",
            "sequence_no",
            name="uq_conversation_messages_conversation_sequence",
        ),
    )
    op.create_index(
        "ix_conversation_messages_conversation_id",
        "conversation_messages",
        ["conversation_id"],
    )
    op.create_index("ix_conversation_messages_trace_id", "conversation_messages", ["trace_id"])
    op.create_index("ix_conversation_messages_approval_id", "conversation_messages", ["approval_id"])
    op.create_index(
        "ix_conversation_messages_refund_request_id",
        "conversation_messages",
        ["refund_request_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_conversation_messages_refund_request_id", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_approval_id", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_trace_id", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_conversation_id", table_name="conversation_messages")
    op.drop_table("conversation_messages")
    op.drop_index("ix_conversations_last_trace_id", table_name="conversations")
    op.drop_index("ix_conversations_case_id", table_name="conversations")
    op.drop_table("conversations")
