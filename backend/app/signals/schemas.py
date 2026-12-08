from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class SignalCreate(BaseModel):
    lead_id: str
    signal_type: str = Field(..., description="leadership_change, rfq_filing, mca_gst_change, patent_grant, competitor_renewal, competitor_review, funding_round")
    title: str
    description: str
    source_url: str | None = None
    publisher: str | None = None
    confidence_score: float = 0.85
    metadata_payload: dict = Field(default_factory=dict)


class SignalActionRequest(BaseModel):
    action_type: str = Field("resurrect_sequence", description="resurrect_sequence, launch_outreach, create_task, notify_rep")
    notes: str | None = None


class SignalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    lead_id: str
    company_name: str | None = None
    signal_type: str
    title: str
    description: str
    source_url: str | None = None
    publisher: str | None = None
    confidence_score: float
    status: str
    action_taken: str | None = None
    metadata_payload: dict
    detected_at: datetime
    created_at: datetime


class SignalStats(BaseModel):
    total_signals: int
    new_signals: int
    resurrected_deals: int
    leadership_triggers: int
    filing_triggers: int
    competitor_triggers: int


# --- GSTIN Radar & Product Auto-Reach Schemas ---

class GSTINRegistrationOut(BaseModel):
    gstin: str
    legal_name: str
    trade_name: str | None = None
    pan: str
    registration_date: str
    state: str
    state_code: str
    city: str
    hub_location: str
    constitution: str
    primary_business: str
    sub_sector: str
    hsn_sac_codes: list[str] = []
    key_director: str
    contact_email: str
    contact_phone: str
    estimated_turnover: str
    indic_language: str
    matched_product_id: str | None = None
    matched_product_name: str
    icp_fit_score: int
    pitch_hook: str


class GSTINAutoReachRequest(BaseModel):
    gstin_data: dict
    channel: str = Field("all", description="sarvam_voice, whatsapp, email, all")
    tone: str = Field("consultative", description="executive, consultative, promotional, vernacular, technical")
    product_id: str | None = None


class GSTINAutoReachResponse(BaseModel):
    status: str
    lead_id: str
    gstin: str
    company_name: str
    tone: str
    channel: str
    matched_product: str
    dispatches: dict
    message: str


class GSTINRadarConfigSchema(BaseModel):
    is_auto_reach_enabled: bool = False
    default_tone: str = "consultative"
    default_channel: str = "all"
    matched_product_id: str | None = None
    target_states: list[str] = []
    min_fit_score: int = 85


class GSTINOutreachPreviewResponse(BaseModel):
    gstin: str
    company_name: str
    tone: str
    matched_product: str
    indic_language: str
    voice_script: str
    whatsapp_message: str
    email_subject: str
    email_body: str

