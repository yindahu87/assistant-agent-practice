from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260626_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "approval_requests",
        sa.Column("approval_id", sa.String(length=80), primary_key=True),
        sa.Column("trace_id", sa.String(length=80), nullable=False),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=False),
        sa.Column("resource_id", sa.String(length=120), nullable=False),
        sa.Column("tool_name", sa.String(length=120), nullable=False),
        sa.Column("args_masked_json", sa.Text(), nullable=False),
        sa.Column("policy_basis_json", sa.Text(), nullable=False),
        sa.Column("recommendation", sa.Text(), nullable=False),
        sa.Column("approval_status", sa.String(length=80), nullable=False),
        sa.Column("approver_id", sa.String(length=120), nullable=True),
        sa.Column("decision_comment", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_approval_requests_trace_id", "approval_requests", ["trace_id"])
    op.create_index("ix_approval_requests_conversation_id", "approval_requests", ["conversation_id"])
    op.create_index("ix_approval_requests_approval_status", "approval_requests", ["approval_status"])

    op.create_table(
        "controlled_execution_keys",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("idempotency_key", sa.String(length=180), nullable=False),
        sa.Column("approval_id", sa.String(length=80), nullable=False),
        sa.Column("tool_name", sa.String(length=120), nullable=False),
        sa.Column("trace_id", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_controlled_execution_keys_idempotency_key",
        "controlled_execution_keys",
        ["idempotency_key"],
        unique=True,
    )
    op.create_index(
        "ix_controlled_execution_keys_approval_id",
        "controlled_execution_keys",
        ["approval_id"],
    )
    op.create_index(
        "ix_controlled_execution_keys_trace_id",
        "controlled_execution_keys",
        ["trace_id"],
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("trace_id", sa.String(length=80), nullable=True),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("actor", sa.String(length=80), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=True),
        sa.Column("resource_id", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_events_conversation_id", "audit_events", ["conversation_id"])
    op.create_index("ix_audit_events_trace_id", "audit_events", ["trace_id"])
    op.create_index("ix_audit_events_action", "audit_events", ["action"])

    op.create_table(
        "metric_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("metric_name", sa.String(length=120), nullable=False),
        sa.Column("metric_value", sa.Integer(), nullable=False),
        sa.Column("source_key", sa.String(length=180), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("conversation_id", "metric_name", "source_key"),
    )
    op.create_index("ix_metric_events_conversation_id", "metric_events", ["conversation_id"])
    op.create_index("ix_metric_events_metric_name", "metric_events", ["metric_name"])


def downgrade() -> None:
    op.drop_index("ix_metric_events_metric_name", table_name="metric_events")
    op.drop_index("ix_metric_events_conversation_id", table_name="metric_events")
    op.drop_table("metric_events")
    op.drop_index("ix_audit_events_action", table_name="audit_events")
    op.drop_index("ix_audit_events_trace_id", table_name="audit_events")
    op.drop_index("ix_audit_events_conversation_id", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_controlled_execution_keys_trace_id", table_name="controlled_execution_keys")
    op.drop_index("ix_controlled_execution_keys_approval_id", table_name="controlled_execution_keys")
    op.drop_index(
        "ix_controlled_execution_keys_idempotency_key",
        table_name="controlled_execution_keys",
    )
    op.drop_table("controlled_execution_keys")
    op.drop_index("ix_approval_requests_approval_status", table_name="approval_requests")
    op.drop_index("ix_approval_requests_conversation_id", table_name="approval_requests")
    op.drop_index("ix_approval_requests_trace_id", table_name="approval_requests")
    op.drop_table("approval_requests")
