"""Telephony carrier engine: phone numbers, SIP trunks, blocklist, call events

Revision ID: 0050_telephony_engine
Revises: 0049_twilio_oauth_states
"""
from alembic import op
import sqlalchemy as sa

revision = "0050_telephony_engine"
down_revision = "0049_twilio_oauth_states"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # CallRecord: carrier-engine columns
    op.add_column("telephony_calls", sa.Column("provider", sa.String(32), nullable=True))
    op.add_column("telephony_calls", sa.Column("provider_call_id", sa.String(128), nullable=True))
    op.add_column("telephony_calls", sa.Column("parent_call_id", sa.String(36), nullable=True))
    op.add_column("telephony_calls", sa.Column("sip_call_id", sa.String(128), nullable=True))
    op.add_column("telephony_calls", sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("telephony_calls", sa.Column("billable_seconds", sa.Integer(), nullable=True))
    op.add_column("telephony_calls", sa.Column("hangup_cause", sa.String(64), nullable=True))
    op.add_column("telephony_calls", sa.Column("sip_response_code", sa.Integer(), nullable=True))
    op.add_column("telephony_calls", sa.Column("error_category", sa.String(64), nullable=True))
    op.add_column("telephony_calls", sa.Column("simulated", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_index("ix_telephony_calls_provider_call_id", "telephony_calls", ["provider_call_id"])

    # TelephonySetting: org calling policy
    op.add_column("telephony_settings", sa.Column("policy_json", sa.JSON(), server_default="{}", nullable=False))

    op.create_table(
        "telephony_phone_numbers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("provider_number_id", sa.String(128), nullable=True),
        sa.Column("e164", sa.String(20), nullable=False),
        sa.Column("country", sa.String(2), nullable=True),
        sa.Column("number_type", sa.String(32), nullable=True),
        sa.Column("friendly_name", sa.String(120), nullable=True),
        sa.Column("capabilities", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        sa.Column("assigned_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("monthly_cost_cents", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=True),
        sa.Column("inbound_route", sa.String(40), server_default="agents", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "e164", name="uq_telephony_org_number"),
    )
    op.create_index("ix_telephony_phone_numbers_organization_id", "telephony_phone_numbers", ["organization_id"])

    op.create_table(
        "telephony_sip_trunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("host", sa.String(255), nullable=False),
        sa.Column("port", sa.Integer(), server_default="5060", nullable=False),
        sa.Column("transport", sa.String(10), server_default="udp", nullable=False),
        sa.Column("auth_type", sa.String(20), server_default="register", nullable=False),
        sa.Column("username", sa.String(120), nullable=True),
        sa.Column("password_encrypted", sa.LargeBinary(), nullable=True),
        sa.Column("caller_ids", sa.JSON(), nullable=True),
        sa.Column("allowed_prefixes", sa.JSON(), nullable=True),
        sa.Column("max_channels", sa.Integer(), server_default="2", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_telephony_sip_trunks_organization_id", "telephony_sip_trunks", ["organization_id"])

    op.create_table(
        "telephony_call_blocklist",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phone_e164", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "phone_e164", name="uq_telephony_blocklist_number"),
    )
    op.create_index("ix_telephony_call_blocklist_organization_id", "telephony_call_blocklist", ["organization_id"])

    op.create_table(
        "telephony_call_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("call_id", sa.String(36), sa.ForeignKey("telephony_calls.id", ondelete="CASCADE"), nullable=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("provider_call_id", sa.String(128), nullable=True),
        sa.Column("provider_event_id", sa.String(160), nullable=True),
        sa.Column("event", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("provider", "provider_event_id", name="uq_call_event_provider_id"),
    )
    op.create_index("ix_telephony_call_events_organization_id", "telephony_call_events", ["organization_id"])
    op.create_index("ix_telephony_call_events_call_id", "telephony_call_events", ["call_id"])
    op.create_index("ix_telephony_call_events_provider_call_id", "telephony_call_events", ["provider_call_id"])


def downgrade() -> None:
    op.drop_table("telephony_call_events")
    op.drop_table("telephony_call_blocklist")
    op.drop_table("telephony_sip_trunks")
    op.drop_table("telephony_phone_numbers")
    op.drop_column("telephony_settings", "policy_json")
    op.drop_index("ix_telephony_calls_provider_call_id", "telephony_calls")
    for col in ("provider", "provider_call_id", "parent_call_id", "sip_call_id",
                "answered_at", "billable_seconds", "hangup_cause",
                "sip_response_code", "error_category", "simulated"):
        op.drop_column("telephony_calls", col)
