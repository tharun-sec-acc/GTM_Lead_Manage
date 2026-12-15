from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class CallRecord(Base):
    """Voice call record with softphone status, recording, transcription, and AI disposition."""

    __tablename__ = "telephony_calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    caller_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    deal_id: Mapped[str | None] = mapped_column(
        ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    direction: Mapped[str] = mapped_column(String(16), default="outbound", server_default="outbound", nullable=False)  # inbound, outbound
    from_number: Mapped[str] = mapped_column(String(32), nullable=False)
    to_number: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="initiated", server_default="initiated", nullable=False)  # initiated, ringing, in_progress, completed, busy, failed, no_answer
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    recording_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    sentiment: Mapped[str | None] = mapped_column(String(32), nullable=True)  # positive, neutral, negative
    disposition_code: Mapped[str | None] = mapped_column(String(64), nullable=True)  # connected_interested, left_voicemail, call_back_later, not_interested, gatekeeper, wrong_number
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # --- carrier-engine fields (migration 0050) ---
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)  # twilio, vonage, telnyx, asterisk, simulator
    provider_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    parent_call_id: Mapped[str | None] = mapped_column(String(36), nullable=True)  # self-FK leg grouping
    sip_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    billable_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hangup_cause: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sip_response_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # --- runtime pipeline (migration 0052) ---
    recording_status: Mapped[str] = mapped_column(String(20), default="none", server_default="none", nullable=False)
    # none | queued | downloading | stored | failed
    transcript_status: Mapped[str] = mapped_column(String(20), default="none", server_default="none", nullable=False)
    # none | queued | transcribing | done | failed | skipped
    recording_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    recording_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recording_original_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    recording_retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recording_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary_status: Mapped[str] = mapped_column(String(20), default="none", server_default="none", nullable=False)
    # none | queued | done | failed
    fact_status: Mapped[str] = mapped_column(String(20), default="none", server_default="none", nullable=False)
    # none | queued | done | failed | skipped
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TelephonyPhoneNumber(Base):
    """An organization-owned telephone number on a carrier connection."""

    __tablename__ = "telephony_phone_numbers"
    __table_args__ = (
        UniqueConstraint("organization_id", "e164", name="uq_telephony_org_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_number_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    e164: Mapped[str] = mapped_column(String(20), nullable=False)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    number_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    friendly_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    capabilities: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active", nullable=False)
    # active | pending_release | released | suspended
    assigned_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    monthly_cost_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    inbound_route: Mapped[str] = mapped_column(String(40), default="agents", server_default="agents", nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=True)


class TelephonySipTrunk(Base):
    """Bring-your-own SIP trunk terminating on the Asterisk engine."""

    __tablename__ = "telephony_sip_trunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    host: Mapped[str] = mapped_column(String(255), nullable=False)
    port: Mapped[int] = mapped_column(Integer, default=5060, server_default="5060", nullable=False)
    transport: Mapped[str] = mapped_column(String(10), default="udp", server_default="udp", nullable=False)  # udp, tcp, tls
    auth_type: Mapped[str] = mapped_column(String(20), default="register", server_default="register", nullable=False)  # register, ip
    username: Mapped[str | None] = mapped_column(String(120), nullable=True)
    password_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    caller_ids: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    allowed_prefixes: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    max_channels: Mapped[int] = mapped_column(Integer, default=2, server_default="2", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    # --- engine sync state (migration 0052) ---
    sync_status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending", nullable=False)
    # pending | synchronizing | active | failed | disabled
    sync_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=True)


class TelephonyExtension(Base):
    """Per-user SIP WebRTC endpoint provisioned on the Asterisk engine."""

    __tablename__ = "telephony_extensions"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_telephony_ext_user"),
        UniqueConstraint("extension", name="uq_telephony_ext_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    extension: Mapped[str] = mapped_column(String(8), nullable=False)  # e.g. 1001
    sip_username: Mapped[str] = mapped_column(String(120), nullable=False)
    password_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    sync_status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending", nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, nullable=True)


class CallBlocklist(Base):
    """Org-scoped calling restrictions (DNC / suppression for voice)."""

    __tablename__ = "telephony_call_blocklist"
    __table_args__ = (
        UniqueConstraint("organization_id", "phone_e164", name="uq_telephony_blocklist_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    phone_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, nullable=True)


class CallEvent(Base):
    """Append-only, idempotent carrier event log. Source of truth for call
    lifecycle transitions — CallRecord.status is a projection of this."""

    __tablename__ = "telephony_call_events"
    __table_args__ = (
        UniqueConstraint("provider", "provider_event_id", name="uq_call_event_provider_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    call_id: Mapped[str | None] = mapped_column(
        ForeignKey("telephony_calls.id", ondelete="CASCADE"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    provider_event_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    event: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TelephonySetting(Base):
    """Organization-level telephony softphone provider configuration."""

    __tablename__ = "telephony_settings"
    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_telephony_org_settings"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), default="mock", server_default="mock", nullable=False)  # twilio, plivo, mock
    phone_number: Mapped[str] = mapped_column(String(32), default="+1-555-0100", server_default="+1-555-0100", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    auto_record: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    auto_transcribe: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    policy_json: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
