from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, model_validator


class CallInitiate(BaseModel):
    to_number: str = Field(..., max_length=32)
    lead_id: str | None = None
    deal_id: str | None = None
    from_number: str | None = Field(default=None, max_length=32)
    provider: str | None = Field(default=None, max_length=32)
    idempotency_key: str | None = Field(default=None, max_length=80)


class CallDialRequest(BaseModel):
    """Real outbound call through the carrier engine (policy-enforced)."""
    to_number: str = Field(..., max_length=32)
    from_number: str | None = Field(default=None, max_length=32)
    lead_id: str | None = None
    deal_id: str | None = None
    provider: str | None = Field(default=None, max_length=32)


class CallHoldRequest(BaseModel):
    on_hold: bool = True


class CallTransferRequest(BaseModel):
    target: str = Field(..., max_length=64)  # extension, SIP URI, or E.164


class CallDispositionRequest(BaseModel):
    disposition: str = Field(..., max_length=64)
    notes: str | None = Field(default=None, max_length=4000)


class CallNoteRequest(BaseModel):
    note: str = Field(..., max_length=4000)


class PhoneNumberCreate(BaseModel):
    e164: str = Field(..., max_length=20)
    provider: str = Field(..., max_length=32)
    provider_number_id: str | None = Field(default=None, max_length=128)
    friendly_name: str | None = Field(default=None, max_length=120)
    assigned_user_id: str | None = None
    monthly_cost_cents: int | None = None
    currency: str | None = Field(default=None, max_length=3)


class PhoneNumberAssign(BaseModel):
    assigned_user_id: str | None = None
    inbound_route: str | None = Field(default=None, max_length=40)


class SipTrunkCreate(BaseModel):
    name: str = Field(..., max_length=120)
    host: str = Field(..., max_length=255)
    port: int = Field(default=5060, ge=1, le=65535)
    transport: str = Field(default="udp", pattern="^(udp|tcp|tls)$")
    auth_type: str = Field(default="register", pattern="^(register|ip)$")
    username: str | None = Field(default=None, max_length=120)
    password: str | None = Field(default=None, max_length=200)
    caller_ids: list[str] = Field(default_factory=list)
    allowed_prefixes: list[str] = Field(default_factory=list)
    max_channels: int = Field(default=2, ge=1, le=500)


class CallBlockRequest(BaseModel):
    phone_e164: str = Field(..., max_length=20)
    reason: str | None = Field(default=None, max_length=120)


class CallUpdate(BaseModel):
    status: str = "completed"  # initiated, ringing, in_progress, completed, busy, failed, no_answer
    duration_seconds: int = 0
    disposition_code: str | None = None
    notes: str | None = None


class CallResponse(BaseModel):
    id: str
    organization_id: str
    caller_user_id: str | None
    lead_id: str | None
    deal_id: str | None
    direction: str
    from_number: str
    to_number: str
    status: str
    duration_seconds: int
    recording_url: str | None
    transcript: str | None
    ai_summary: str | None
    sentiment: str | None
    disposition_code: str | None
    notes: str | None
    provider: str | None = None
    provider_call_id: str | None = None
    simulated: bool = False
    answered_at: datetime | None = None
    billable_seconds: int | None = None
    hangup_cause: str | None = None
    sip_response_code: int | None = None
    error_category: str | None = None
    created_at: datetime
    ended_at: datetime | None

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="after")
    def hide_placeholder_audio(self):
        if self.recording_url == f"/audio/recordings/call_{self.id}.mp3":
            self.recording_url = self.transcript = self.ai_summary = self.sentiment = None
        return self


class TelephonySettingUpdate(BaseModel):
    provider: str = "mock"  # twilio, plivo, mock
    phone_number: str = "+1-555-0100"
    is_active: bool = True
    auto_record: bool = True
    auto_transcribe: bool = True


class TelephonySettingResponse(BaseModel):
    id: str
    organization_id: str
    provider: str
    phone_number: str
    is_active: bool
    auto_record: bool
    auto_transcribe: bool

    model_config = ConfigDict(from_attributes=True)


class SarvamOutboundCallRequest(BaseModel):
    to_number: str = Field(..., max_length=32)
    lead_id: str | None = None
    lead_name: str = "Lead Executive"
    company_name: str = "Enterprise Logistics"
    language: str = "hi-IN"
    agent_persona: str = "Priya (Senior Fleet Solutions Specialist)"
    objective: str = "AIS-140 Compliance & Fleet Electrification"


class SarvamTurnRequest(BaseModel):
    call_id: str
    user_speech_transcript: str
    lead_name: str = "Lead Executive"
    company_name: str = "Enterprise Logistics"
    language: str = "hi-IN"


class SarvamCompleteCallRequest(BaseModel):
    lead_id: str | None = None
    disposition_code: str = "connected_interested"
    duration_seconds: int = 45
    transcript_turns: list[dict] = Field(default_factory=list)
    auto_send_whatsapp: bool = True
    auto_schedule_crm: bool = True


class WebCallCreateRequest(BaseModel):
    lead_id: str | None = None
    recipient_name: str = "Prospective Buyer"
    purpose: str = "Live Product Demo & Solution Architecture"


class WebCallLinkResponse(BaseModel):
    call_id: str
    webcall_url: str
    recipient_name: str
    purpose: str
    webrtc_session_id: str
    created_at: str


class WebCallSessionInfo(BaseModel):
    call_id: str
    organization_id: str
    organization_name: str
    agent_name: str
    recipient_name: str
    purpose: str
    status: str
    stun_turn_server: str
    audio_codec: str
    webrtc_session_id: str


class BatchAgentCampaignRequest(BaseModel):
    lead_ids: list[str]
    language: str = "hi-IN"
    agent_persona: str = "Priya (Senior Fleet Solutions Specialist)"
    objective: str = "AIS-140 Compliance & Fleet Electrification"


class BatchAgentCampaignResponse(BaseModel):
    campaign_id: str
    dispatched_count: int
    success_count: int
    failed_count: int
    language: str
    agent_persona: str
    call_records: list[dict]
