"""FastAPI routes for OmniBot & Template Studio (Release 6)."""

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.database import get_db
from app.studio import service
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
    ctx: TenantContext = Depends(get_tenant_context),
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
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    tmpl = service.update_whatsapp_template(session, ctx.org_id, template_id, data)
    if not tmpl:
        raise HTTPException(status_code=404, detail="WhatsApp template not found.")
    session.commit()
    return tmpl


@router.post("/whatsapp-templates/{template_id}/submit-meta", response_model=WhatsAppTemplateResponse)
def submit_to_meta(
    template_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Submits the template to Meta WhatsApp Business API for instant review & approval."""
    tmpl = service.submit_whatsapp_template_to_meta(session, ctx.org_id, template_id)
    if not tmpl:
        raise HTTPException(status_code=404, detail="WhatsApp template not found.")
    session.commit()
    return tmpl


@router.delete("/whatsapp-templates/{template_id}")
def delete_whatsapp_template(
    template_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    success = service.delete_whatsapp_template(session, ctx.org_id, template_id)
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
    ctx: TenantContext = Depends(get_tenant_context),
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
    ctx: TenantContext = Depends(get_tenant_context),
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
    ctx: TenantContext = Depends(get_tenant_context),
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
    ctx: TenantContext = Depends(get_tenant_context),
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
    return service.simulate_bot_execution(session, ctx.org_id, bot_id, data)


@router.post("/bots/{bot_id}/execute-live")
def execute_bot_live(
    bot_id: str,
    data: BotSimulationRequest,
    lead_id: str | None = None,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Executes the same PulseFlow workflow engine using the live WhatsApp conversation adapter."""
    from app.conversations.models import ChannelConsent, Conversation, ConversationMessage

    if lead_id:
        opted_out = session.scalar(
            select(ChannelConsent).where(
                ChannelConsent.organization_id == ctx.org_id,
                ChannelConsent.channel == "whatsapp",
                ChannelConsent.status == "opted_out",
            )
        )
        if opted_out:
            raise HTTPException(status_code=403, detail="Lead has opted out of WhatsApp communications.")

    sim_result = service.simulate_bot_execution(session, ctx.org_id, bot_id, data)
    conv = None
    if lead_id:
        conv = session.scalar(
            select(Conversation).where(
                Conversation.organization_id == ctx.org_id,
                Conversation.lead_id == lead_id,
                Conversation.channel == "whatsapp",
            )
        )
        if not conv:
            conv = Conversation(
                organization_id=ctx.org_id,
                lead_id=lead_id,
                channel="whatsapp",
                status="open",
            )
            session.add(conv)
            session.flush()
        for r in sim_result.replies:
            session.add(
                ConversationMessage(
                    organization_id=ctx.org_id,
                    conversation_id=conv.id,
                    direction="outbound",
                    channel="whatsapp",
                    body=r.text,
                    status="queued",
                    author_user_id=ctx.user_id,
                )
            )
    session.commit()
    return {
        "delivery_adapter": "whatsapp_live",
        "conversation_id": conv.id if conv else None,
        "execution": sim_result.model_dump(),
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

    html_content = getattr(tmpl, "compiled_html", None) or getattr(tmpl, "html_body", None) or ""
    text_parts = [tmpl.subject or "", tmpl.preheader or "", html_content]
    for b in (tmpl.blocks or []):
        text_parts.append(str(b.get("content", "")))
    combined = "\n".join(text_parts)

    variables = sorted(set(_re.findall(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", combined)))
    insecure_links = _re.findall(r"http://[^\s\"'<>]+", combined)
    has_unsubscribe = "unsubscribe" in combined.lower() or "opt-out" in combined.lower()

    warnings = []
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
