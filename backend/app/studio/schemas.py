"""Pydantic schemas for OmniBot & Template Studio."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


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


class WhatsAppTemplateSubmission(BaseModel):
    body_examples: list[str] = Field(default_factory=list, max_length=30)
    header_example: str | None = Field(default=None, max_length=100)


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


    @model_validator(mode="after")
    def hide_simulated_approval(self):
        if not self.meta_template_id or not (
            self.meta_template_id.isascii() and self.meta_template_id.isdecimal()
        ):
            self.meta_status = "draft"
            self.meta_template_id = None
            self.quality_rating = "UNKNOWN"
        return self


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
    type: Literal["trigger", "message", "question", "condition", "switch", "ai_agent", "handoff", "booking", "webhook"]
    title: str
    data: Dict[str, Any]
    next_node_id: Optional[str] = None


def _validate_bot_links(nodes: list[BotFlowNode]) -> list[BotFlowNode]:
    ids = {node.id for node in nodes}
    if len(ids) != len(nodes) or any(not node.id.strip() or not node.title.strip() for node in nodes):
        raise ValueError("Every step needs a unique ID and a name.")
    for node in nodes:
        targets = [node.next_node_id]
        if node.type in {"condition", "switch"}:
            branches = node.data.get("branches") or []
            if not isinstance(branches, list) or any(not isinstance(branch, dict) for branch in branches):
                raise ValueError("Branches must be a list of rules.")
            if any(not branch.get("next_node_id") for branch in branches):
                raise ValueError(f"Choose a step for each branch on {node.title}.")
            targets.extend(branch.get("next_node_id") for branch in branches)
            targets.append(node.data.get("default_node_id"))
        if any(target is not None and (not isinstance(target, str) or target not in ids) for target in targets):
            raise ValueError(f"A link from {node.title} points to a missing step.")
        if node.type == "question":
            field = node.data.get("save_to_field", "notes")
            options = node.data.get("options") or []
            if not isinstance(field, str) or not isinstance(options, list):
                raise ValueError(f"Check the answer field and options on {node.title}.")
    return nodes


class PulseBotFlowCreate(BaseModel):
    name: str
    trigger_keyword: str
    trigger_type: str = "keyword"
    description: Optional[str] = None
    nodes: List[BotFlowNode] = Field(default_factory=list, max_length=100)
    is_active: bool = True

    @model_validator(mode="after")
    def validate_links(self):
        _validate_bot_links(self.nodes)
        return self


class PulseBotFlowUpdate(BaseModel):
    name: Optional[str] = None
    trigger_keyword: Optional[str] = None
    trigger_type: Optional[str] = None
    description: Optional[str] = None
    nodes: Optional[List[BotFlowNode]] = Field(default=None, max_length=100)
    is_active: Optional[bool] = None

    @model_validator(mode="after")
    def validate_links(self):
        if self.nodes is not None:
            _validate_bot_links(self.nodes)
        return self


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
    message: str = Field(max_length=4000)
    session_state: Optional[Dict[str, Any]] = None
    single_step: bool = False
    contact_name: Optional[str] = "Tharun JS"
    company_name: Optional[str] = "VRL Logistics Ltd"


class BotReplyItem(BaseModel):
    text: str
    buttons: Optional[List[Dict[str, str]]] = None
    media_url: Optional[str] = None


class BotTraceStep(BaseModel):
    node_id: str
    node_type: str
    title: str
    outcome: str
    next_node_id: Optional[str] = None


class BotSimulationResponse(BaseModel):
    replies: List[BotReplyItem]
    quick_replies: List[str] = Field(default_factory=list)
    next_state: Dict[str, Any]
    captured_lead_fields: Dict[str, Any]
    is_human_handoff: bool = False
    action_logs: List[str] = Field(default_factory=list)
    outcome: str = "completed"
    trace: list[BotTraceStep] = Field(default_factory=list)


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
