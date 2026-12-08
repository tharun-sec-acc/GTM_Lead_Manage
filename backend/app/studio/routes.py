"""FastAPI routes for OmniBot & Template Studio (Release 6)."""

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.conversations.models import Conversation
from app.conversations.providers import ChannelNotConfigured, ProviderError
from app.conversations.service import record_note
from app.database import get_db
from app.models import Lead
from app.studio import service
from app.tenant_integrations.service import whatsapp_management_client
from app.studio.schemas import (
    AIGenerateRequest,
    AIGenerateResponse,
    BotSimulationRequest,
    BotSimulationResponse,
    CustomEmailTemplateCreate,
    CustomEmailTemplateResponse,
    CustomEmailTemplateUpdate,
    PulseBotFlowCreate,
    PulseBotFlowResponse,
    PulseBotFlowUpdate,
    WhatsAppTemplateCreate,
    WhatsAppTemplateResponse,
    WhatsAppTemplateSubmission,
    WhatsAppTemplateUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/studio", tags=["OmniBot & Template Studio"])


# -----------------------------------------------------------------------------
# 1. WhatsApp Meta-Compliant Template Routes
# -----------------------------------------------------------------------------

@router.get("/whatsapp-templates", response_model=List[WhatsAppTemplateResponse])
def get_whatsapp_templates(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Lists all WhatsApp message templates for the active organization."""
    return service.list_whatsapp_templates(session, ctx.org_id)


@router.post("/whatsapp-templates", response_model=WhatsAppTemplateResponse, status_code=status.HTTP_201_CREATED)
def create_whatsapp_template(
    data: WhatsAppTemplateCreate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Creates a new WhatsApp message template conforming to Meta Cloud API specifications."""
    try:
        tmpl = service.create_whatsapp_template(session, ctx.org_id, data)
        session.commit()
        return tmpl
    except Exception as exc:
        session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/whatsapp-templates/{template_id}", response_model=WhatsAppTemplateResponse)
def get_whatsapp_template(
    template_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    tmpl = service.get_whatsapp_template(session, ctx.org_id, template_id)
    if not tmpl:
        raise HTTPException(status_code=404, detail="WhatsApp template not found.")
    return tmpl


@router.put("/whatsapp-templates/{template_id}", response_model=WhatsAppTemplateResponse)
def update_whatsapp_template(
    template_id: str,
    data: WhatsAppTemplateUpdate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    try:
        tmpl = service.update_whatsapp_template(session, ctx.org_id, template_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not tmpl:
        raise HTTPException(status_code=404, detail="WhatsApp template not found.")
    session.commit()
    return tmpl


def _apply_meta_operation(session: Session, ctx: TenantContext, template_id: str, submission: WhatsAppTemplateSubmission | None = None):
    template = service.get_whatsapp_template(session, ctx.org_id, template_id, lock=True)
    if not template:
        raise HTTPException(status_code=404, detail="WhatsApp template not found.")
    try:
        client = whatsapp_management_client(session, ctx.org_id)
        if submission is None:
            service.refresh_whatsapp_template(template, client)
        else:
            service.submit_whatsapp_template_to_meta(template, client, submission)
    except ChannelNotConfigured as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    session.commit()
    return template


@router.post("/whatsapp-templates/{template_id}/submit-meta", response_model=WhatsAppTemplateResponse)
def submit_to_meta(
    template_id: str,
    data: WhatsAppTemplateSubmission | None = None,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Submit the saved draft for review with the workspace's WhatsApp account."""
    return _apply_meta_operation(session, ctx, template_id, data or WhatsAppTemplateSubmission())


@router.post("/whatsapp-templates/{template_id}/refresh-meta", response_model=WhatsAppTemplateResponse)
def refresh_meta_status(
    template_id: str,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Refresh review status for a template on the workspace's WhatsApp account."""
    return _apply_meta_operation(session, ctx, template_id)


@router.delete("/whatsapp-templates/{template_id}")
def delete_whatsapp_template(
    template_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    try:
        success = service.delete_whatsapp_template(session, ctx.org_id, template_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not success:
        raise HTTPException(status_code=404, detail="WhatsApp template not found.")
    session.commit()
    return {"message": "WhatsApp template deleted successfully."}


# -----------------------------------------------------------------------------
# 2. Visual Drag & Drop Custom Email Template Routes
# -----------------------------------------------------------------------------

@router.get("/email-templates", response_model=List[CustomEmailTemplateResponse])
def get_email_templates(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Lists visual custom email templates."""
    return service.list_email_templates(session, ctx.org_id)


@router.post("/email-templates", response_model=CustomEmailTemplateResponse, status_code=status.HTTP_201_CREATED)
def create_email_template(
    data: CustomEmailTemplateCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Saves a block-based visual email template with liquid variables."""
    try:
        tmpl = service.create_email_template(session, ctx.org_id, data)
        session.commit()
        return tmpl
    except Exception as exc:
        session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/email-templates/{template_id}", response_model=CustomEmailTemplateResponse)
def get_email_template(
    template_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    tmpl = service.get_email_template(session, ctx.org_id, template_id)
    if not tmpl:
        raise HTTPException(status_code=404, detail="Email template not found.")
    return tmpl


@router.put("/email-templates/{template_id}", response_model=CustomEmailTemplateResponse)
def update_email_template(
    template_id: str,
    data: CustomEmailTemplateUpdate,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    tmpl = service.update_email_template(session, ctx.org_id, template_id, data)
    if not tmpl:
        raise HTTPException(status_code=404, detail="Email template not found.")
    session.commit()
    return tmpl


@router.delete("/email-templates/{template_id}")
def delete_email_template(
    template_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    success = service.delete_email_template(session, ctx.org_id, template_id)
    if not success:
        raise HTTPException(status_code=404, detail="Email template not found.")
    session.commit()
    return {"message": "Email template deleted successfully."}


# -----------------------------------------------------------------------------
# 3. PulseBot Flow Routes (NotBot Alternative)
# -----------------------------------------------------------------------------

@router.get("/bots", response_model=List[PulseBotFlowResponse])
def get_bots(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Lists all automated chatbot flows."""
    return service.list_bots(session, ctx.org_id)


@router.post("/bots", response_model=PulseBotFlowResponse, status_code=status.HTTP_201_CREATED)
def create_bot(
    data: PulseBotFlowCreate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Creates a new conversational chatbot flow with trigger keywords and logic nodes."""
    try:
        bot = service.create_bot(session, ctx.org_id, data)
        session.commit()
        return bot
    except Exception as exc:
        session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/bots/{bot_id}", response_model=PulseBotFlowResponse)
def get_bot(
    bot_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    bot = service.get_bot(session, ctx.org_id, bot_id)
    if not bot:
        raise HTTPException(status_code=404, detail="Bot flow not found.")
    return bot


@router.put("/bots/{bot_id}", response_model=PulseBotFlowResponse)
def update_bot(
    bot_id: str,
    data: PulseBotFlowUpdate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    bot = service.update_bot(session, ctx.org_id, bot_id, data)
    if not bot:
        raise HTTPException(status_code=404, detail="Bot flow not found.")
    session.commit()
    return bot


@router.post("/bots/{bot_id}/toggle", response_model=PulseBotFlowResponse)
def toggle_bot(
    bot_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    bot = service.toggle_bot_active(session, ctx.org_id, bot_id)
    if not bot:
        raise HTTPException(status_code=404, detail="Bot flow not found.")
    session.commit()
    return bot


@router.delete("/bots/{bot_id}")
def delete_bot(
    bot_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    success = service.delete_bot(session, ctx.org_id, bot_id)
    if not success:
        raise HTTPException(status_code=404, detail="Bot flow not found.")
    session.commit()
    return {"message": "Bot flow deleted successfully."}


@router.post("/bots/{bot_id}/simulate", response_model=BotSimulationResponse)
def simulate_bot(
    bot_id: str,
    data: BotSimulationRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Executes a turn in the simulated WhatsApp smartphone chat emulator."""
    try:
        return service.simulate_bot_execution(session, ctx.org_id, bot_id, data)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/bots/{bot_id}/prepare-reply")
@router.post("/bots/{bot_id}/execute-live", deprecated=True)
def prepare_bot_reply(
    bot_id: str,
    data: BotSimulationRequest,
    lead_id: str | None = None,
    conversation_id: str | None = None,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Preview a bot reply or put it in an existing WhatsApp conversation as an internal note."""
    if not service.get_bot(session, ctx.org_id, bot_id):
        raise HTTPException(status_code=404, detail="Bot flow not found.")

    conversation = None
    if lead_id or conversation_id:
        query = select(Conversation).join(Lead, Lead.id == Conversation.lead_id).where(
            Conversation.organization_id == ctx.org_id,
            Conversation.channel == "whatsapp",
            Lead.organization_id == ctx.org_id,
        )
        if lead_id:
            query = query.where(Lead.id == lead_id)
        if conversation_id:
            query = query.where(Conversation.id == conversation_id)
        matches = session.scalars(query.limit(2)).all()
        if not matches:
            raise HTTPException(status_code=404, detail="WhatsApp conversation not found in this workspace.")
        if len(matches) != 1:
            raise HTTPException(status_code=409, detail="Choose the specific WhatsApp conversation for this draft.")
        conversation = matches[0]

    if conversation and conversation.status != "open":
        raise HTTPException(status_code=409, detail="Open this conversation before saving a draft.")
    if conversation:
        lead = session.get(Lead, conversation.lead_id)
        data = data.model_copy(update={"company_name": lead.company_name, "contact_name": "there"})
    result = service.simulate_bot_execution(session, ctx.org_id, bot_id, data)
    note = None
    if conversation and any(step.outcome == "scripted_reply" for step in result.trace):
        raise HTTPException(status_code=422, detail="Scripted knowledge replies are available in the preview only.")
    if conversation and result.replies and result.outcome in {"completed", "waiting_for_input", "handoff_requested"}:
        note = record_note(
            session, conversation,
            body="\n\n".join(reply.text for reply in result.replies),
            user_id=ctx.user_id,
            bot_draft=True,
        )
    return {
        "delivery_adapter": "inbox_note" if note else "preview",
        "conversation_id": conversation.id if conversation else None,
        "note_id": note.id if note else None,
        "execution": result.model_dump(),
    }


@router.post("/bots/{bot_id}/clone", response_model=PulseBotFlowResponse, status_code=status.HTTP_201_CREATED)
def clone_bot_flow(
    bot_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Clones an existing bot flow as a new draft version for safe iteration and rollback."""
    src = service.get_bot(session, ctx.org_id, bot_id)
    if not src:
        raise HTTPException(status_code=404, detail="Bot flow not found.")
    cloned = service.create_bot(
        session,
        ctx.org_id,
        PulseBotFlowCreate(
            name=f"{src.name} (Copy)",
            trigger_keyword=f"{src.trigger_keyword}_copy",
            trigger_type=src.trigger_type,
            description=src.description,
            nodes=src.nodes or [],
        ),
    )
    session.commit()
    session.refresh(cloned)
    return cloned


@router.get("/bots/{bot_id}/analytics")
def get_bot_analytics(
    bot_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Returns flow execution telemetry: completion rate, human handoff rate, and node count."""
    bot = service.get_bot(session, ctx.org_id, bot_id)
    if not bot:
        raise HTTPException(status_code=404, detail="Bot flow not found.")
    total = max(bot.total_conversations, 0)
    completion_rate = round((bot.resolved_by_bot / total) * 100.0, 1) if total > 0 else 0.0
    handoff_rate = round((bot.transferred_to_human / total) * 100.0, 1) if total > 0 else 0.0
    return {
        "bot_id": bot.id,
        "name": bot.name,
        "node_count": len(bot.nodes or []),
        "total_conversations": total,
        "resolved_by_bot": bot.resolved_by_bot,
        "transferred_to_human": bot.transferred_to_human,
        "completion_rate_pct": completion_rate,
        "handoff_rate_pct": handoff_rate,
    }


@router.post("/email-templates/{template_id}/qa-check")
def qa_check_email_template(
    template_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Runs pre-send QA checks: variable syntax, HTTPS link hygiene, and unsubscribe compliance."""
    import re as _re

    tmpl = service.get_email_template(session, ctx.org_id, template_id)
    if not tmpl:
        raise HTTPException(status_code=404, detail="Email template not found.")

    from html.parser import HTMLParser
    from urllib.parse import urlsplit

    class AnchorLinks(HTMLParser):
        def __init__(self):
            super().__init__()
            self.links: list[str] = []

        def handle_starttag(self, tag, attrs):
            if tag == "a":
                self.links.append(dict(attrs).get("href") or "")

    html_content = tmpl.html_content or ""
    anchors = AnchorLinks()
    anchors.feed(html_content)
    text_parts = [tmpl.subject or "", tmpl.preheader or "", html_content]
    for b in (tmpl.blocks or []):
        content = b.get("content", {})
        text_parts.append(str(content))
        if isinstance(content, dict):
            for key in ("url", "link", "href"):
                if key in content:
                    anchors.links.append(str(content[key] or ""))
    combined = "\n".join(text_parts)

    variables = sorted(set(_re.findall(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", combined)))
    insecure_links = _re.findall(r"http://[^\s\"'<>]+", combined)
    has_unsubscribe = "unsubscribe" in combined.lower() or "opt-out" in combined.lower()

    invalid_links = []
    for href in anchors.links:
        href = href.strip()
        if _re.fullmatch(r"\{\{\s*[a-zA-Z0-9_]+\s*\}\}", href):
            continue
        try:
            target = urlsplit(href)
            valid = (
                (target.scheme in {"http", "https"} and bool(target.hostname))
                or (target.scheme in {"mailto", "tel"} and bool(target.path))
            ) and not any(character.isspace() for character in href)
        except ValueError:
            valid = False
        if not valid:
            invalid_links.append(href)
    broken_variables = _re.sub(r"\{\{\s*[a-zA-Z0-9_]+\s*\}\}", "", combined)

    warnings = []
    if invalid_links:
        warnings.append(f"Found {len(invalid_links)} empty or invalid link(s).")
    if "{{" in broken_variables or "}}" in broken_variables:
        warnings.append("Check the formatting of template variables.")
    if insecure_links:
        warnings.append(f"Found {len(insecure_links)} non-HTTPS link(s) that may hurt deliverability.")
    if not has_unsubscribe:
        warnings.append("Missing unsubscribe / opt-out notice in footer.")
    if not (tmpl.subject or "").strip():
        warnings.append("Subject line is empty.")

    return {
        "template_id": tmpl.id,
        "passed": len(warnings) == 0,
        "variables_detected": variables,
        "insecure_links": insecure_links,
        "invalid_links": invalid_links,
        "link_check_mode": "syntax_only",
        "has_unsubscribe": has_unsubscribe,
        "warnings": warnings,
        "open_tracking_note": "Email opens are approximate engagement signals and not definitive proof of reading.",
    }


@router.get("/deliverability/dns-check")
def check_domain_deliverability_dns(
    domain: str,
    ctx: TenantContext = Depends(get_tenant_context),
):
    """Verifies real DNS MX resolution for a sending domain and reports SPF/DMARC guidance."""
    import socket

    clean_domain = domain.strip().lower().lstrip("@")
    if not clean_domain or "." not in clean_domain:
        raise HTTPException(status_code=400, detail="Valid domain is required.")
    dns_resolved = False
    resolved_ips: list[str] = []
    try:
        infos = socket.getaddrinfo(clean_domain, None)
        resolved_ips = sorted({info[4][0] for info in infos})[:4]
        dns_resolved = len(resolved_ips) > 0
    except OSError:
        dns_resolved = False

    return {
        "domain": clean_domain,
        "dns_resolved": dns_resolved,
        "resolved_ips": resolved_ips,
        "recommended_records": {
            "spf": f"v=spf1 include:_spf.google.com ~all",
            "dmarc": f"v=DMARC1; p=quarantine; rua=mailto:dmarc@{clean_domain}",
        },
        "tracking_note": "Email opens are approximate engagement signals; rely on replies and clicks for definitive intent.",
    }


# -----------------------------------------------------------------------------
# 4. Omnipresent AI Assistant Generator
# -----------------------------------------------------------------------------

@router.post("/ai/generate", response_model=AIGenerateResponse)
@router.post("/ai-generate", response_model=AIGenerateResponse)
def ai_generate_studio_asset(
    data: AIGenerateRequest,
    ctx: TenantContext = Depends(get_tenant_context),
):
    """Generates complete templates, bot flows, and pipelines from natural language prompts."""
    return service.generate_ai_asset(data)
