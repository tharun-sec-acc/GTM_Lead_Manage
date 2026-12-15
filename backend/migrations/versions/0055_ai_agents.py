"""Configurable AI agents: definitions, approvals and action logs

Revision ID: 0055_ai_agents
Revises: 0054_portals
"""
from alembic import op
import sqlalchemy as sa

revision = "0055_ai_agents"
down_revision = "0054_portals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_definitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("agent_type", sa.String(50), nullable=False, server_default="custom"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("system_prompt", sa.Text(), nullable=True),
        sa.Column("tools", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("provider", sa.String(30), nullable=False, server_default="auto"),
        sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("max_steps", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "slug", name="uq_ai_agent_definition_slug"),
    )
    op.create_index("ix_ai_agent_definitions_organization_id", "ai_agent_definitions", ["organization_id"])

    op.create_table(
        "ai_agent_action_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "agent_definition_id",
            sa.String(36),
            sa.ForeignKey("ai_agent_definitions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "run_log_id",
            sa.String(36),
            sa.ForeignKey("ai_agent_run_logs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action_type", sa.String(50), nullable=False),
        sa.Column("target_entity_type", sa.String(40), nullable=True),
        sa.Column("target_entity_id", sa.String(64), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="completed"),
        sa.Column("request", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("result", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ai_agent_action_logs_organization_id", "ai_agent_action_logs", ["organization_id"])
    op.create_index("ix_ai_agent_action_logs_agent_definition_id", "ai_agent_action_logs", ["agent_definition_id"])
    op.create_index("ix_ai_agent_action_logs_run_log_id", "ai_agent_action_logs", ["run_log_id"])
    op.create_index("ix_ai_agent_action_logs_action_type", "ai_agent_action_logs", ["action_type"])

    op.create_table(
        "ai_agent_approvals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "agent_definition_id",
            sa.String(36),
            sa.ForeignKey("ai_agent_definitions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "run_log_id",
            sa.String(36),
            sa.ForeignKey("ai_agent_run_logs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action_type", sa.String(50), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("requested_by_id", sa.String(36), nullable=True),
        sa.Column("decided_by_id", sa.String(36), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ai_agent_approvals_organization_id", "ai_agent_approvals", ["organization_id"])
    op.create_index("ix_ai_agent_approvals_agent_definition_id", "ai_agent_approvals", ["agent_definition_id"])
    op.create_index("ix_ai_agent_approvals_run_log_id", "ai_agent_approvals", ["run_log_id"])


def downgrade() -> None:
    op.drop_index("ix_ai_agent_approvals_run_log_id", table_name="ai_agent_approvals")
    op.drop_index("ix_ai_agent_approvals_agent_definition_id", table_name="ai_agent_approvals")
    op.drop_index("ix_ai_agent_approvals_organization_id", table_name="ai_agent_approvals")
    op.drop_table("ai_agent_approvals")

    op.drop_index("ix_ai_agent_action_logs_action_type", table_name="ai_agent_action_logs")
    op.drop_index("ix_ai_agent_action_logs_run_log_id", table_name="ai_agent_action_logs")
    op.drop_index("ix_ai_agent_action_logs_agent_definition_id", table_name="ai_agent_action_logs")
    op.drop_index("ix_ai_agent_action_logs_organization_id", table_name="ai_agent_action_logs")
    op.drop_table("ai_agent_action_logs")

    op.drop_index("ix_ai_agent_definitions_organization_id", table_name="ai_agent_definitions")
    op.drop_table("ai_agent_definitions")
