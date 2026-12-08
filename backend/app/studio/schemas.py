"""Pydantic schemas for OmniBot & Template Studio."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


# -----------------------------------------------------------------------------
# 1. WhatsApp Template Schemas
# -----------------------------------------------------------------------------

class WhatsAppButton(BaseModel):
    type: Literal["QUICK_REPLY", "URL", "PHONE_NUMBER"]
    text: str
    url: Optional[str] = None
    phone_number: Optional[str] = None


class WhatsAppTemplateCreate(BaseModel):
    name: str = Field(..., max_length=150, description="Unique template identifier (lowercase snake_case)")
    category: Literal["MARKETING", "UTILITY", "AUTHENTICATION"] = "MARKETING"
    language: str = "en_US"
    header_type: Literal["NONE", "TEXT", "IMAGE", "DOCUMENT", "VIDEO"] = "NONE"
    header_content: Optional[str] = None
    body_text: str = Field(..., description="Message body with {{1}}, {{2}} liquid variables")
    footer_text: Optional[str] = None
    buttons: List[WhatsAppButton] = Field(default_factory=list)


class WhatsAppTemplateUpdate(BaseModel):
    category: Optional[Literal["MARKETING", "UTILITY", "AUTHENTICATION"]] = None
    language: Optional[str] = None
    header_type: Optional[Literal["NONE", "TEXT", "IMAGE", "DOCUMENT", "VIDEO"]] = None
    header_content: Optional[str] = None
    body_text: Optional[str] = None
    footer_text: Optional[str] = None
    buttons: Optional[List[WhatsAppButton]] = None


class WhatsAppTemplateResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    category: str
    language: str
    header_type: str
    header_content: Optional[str]
    body_text: str
    footer_text: Optional[str]
    buttons: List[Dict[str, Any]]
    meta_status: str
    meta_template_id: Optional[str]
    quality_rating: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# 2. Custom Visual Email Template Schemas
# -----------------------------------------------------------------------------

class EmailBlock(BaseModel):
    id: str
    type: Literal["header", "hero", "text", "columns", "button", "pricing", "signature", "footer"]
    content: Dict[str, Any]
    styles: Optional[Dict[str, Any]] = None


class CustomEmailTemplateCreate(BaseModel):
    name: str
    subject: str
    preheader: Optional[str] = None
    category: str = "outreach"
    blocks: List[EmailBlock] = Field(default_factory=list)
    html_content: Optional[str] = None


class CustomEmailTemplateUpdate(BaseModel):
    name: Optional[str] = None
    subject: Optional[str] = None
    preheader: Optional[str] = None
    category: Optional[str] = None
    blocks: Optional[List[EmailBlock]] = None
    html_content: Optional[str] = None
    is_active: Optional[bool] = None


class CustomEmailTemplateResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    subject: str
    preheader: Optional[str]
    category: str
    blocks: List[Dict[str, Any]]
    html_content: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# 3. PulseBot Flow Schemas (Alternative to NotBot)
# -----------------------------------------------------------------------------

class BotFlowNode(BaseModel):
    id: str
    type: Literal["trigger", "message", "question", "condition", "ai_agent", "handoff", "booking", "webhook"]
    title: str
    data: Dict[str, Any]
    next_node_id: Optional[str] = None


class PulseBotFlowCreate(BaseModel):
    name: str
    trigger_keyword: str
    trigger_type: str = "keyword"
    description: Optional[str] = None
    nodes: List[BotFlowNode] = Field(default_factory=list)
    is_active: bool = True


class PulseBotFlowUpdate(BaseModel):
    name: Optional[str] = None
    trigger_keyword: Optional[str] = None
    trigger_type: Optional[str] = None
    description: Optional[str] = None
    nodes: Optional[List[BotFlowNode]] = None
    is_active: Optional[bool] = None


class PulseBotFlowResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    trigger_keyword: str
    trigger_type: str
    description: Optional[str]
    nodes: List[Dict[str, Any]]
    is_active: bool
    total_conversations: int
    resolved_by_bot: int
    transferred_to_human: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# 4. Interactive Bot Simulation Schemas
# -----------------------------------------------------------------------------

class BotSimulationRequest(BaseModel):
    message: str
    session_state: Optional[Dict[str, Any]] = None
    contact_name: Optional[str] = "Tharun JS"
    company_name: Optional[str] = "VRL Logistics Ltd"


class BotReplyItem(BaseModel):
    text: str
    buttons: Optional[List[Dict[str, str]]] = None
    media_url: Optional[str] = None


class BotSimulationResponse(BaseModel):
    replies: List[BotReplyItem]
    quick_replies: List[str] = Field(default_factory=list)
    next_state: Dict[str, Any]
    captured_lead_fields: Dict[str, Any]
    is_human_handoff: bool = False
    action_logs: List[str] = Field(default_factory=list)


# -----------------------------------------------------------------------------
# 5. Omnipresent AI Assistant Schemas
# -----------------------------------------------------------------------------

class AIGenerateRequest(BaseModel):
    prompt: str
    target_type: Literal[
        "whatsapp_template",
        "email_template",
        "bot_flow",
        "pipeline_journey",
        "project_sprint",
        "ad_campaign",
    ]
    industry: Optional[str] = "Automotive & Logistics"
    tone: Optional[str] = "Executive Professional"


class AIGenerateResponse(BaseModel):
    target_type: str
    name: str
    generated_content: Dict[str, Any]
    explanation: str
    preview_markdown: str
