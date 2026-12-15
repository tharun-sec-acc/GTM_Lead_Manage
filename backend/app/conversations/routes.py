"""Omnichannel inbox API: conversations, replies, consent and webhooks.

Reads need tenant context, writes need ``rep``, and channel accounts / consent
administration need ``manager``.
"""

import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.auth.models import AuditLog, OAuthConnection, Organization, OrganizationMember
from app.config import settings
from app.conversations import service
from app.conversations.models import Conversation, ConversationAccount, ConversationMessage
from app.conversations.providers import (
    ChannelNotConfigured,
    ProviderError,
    SendingDisabled,
)
from app.conversations.schemas import (
    AccountCreate,
    ConsentRequest,
    ConversationBulkRequest,
    ConversationCreate,
    ConversationSnoozeRequest,
    ConversationUpdate,
    NoteRequest,
    ReplyRequest,
    SmsInboundWebhook,
)
from app.conversations.service import (
    ConversationAccount,
    consent_token,
    consent_from_token,
)
from app.conversations.service import ConsentBlocked
from app.database import get_db
from app.models import Lead

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/inbox", tags=["Omnichannel Inbox"])
webhook_router = APIRouter(prefix="/public/webhooks", tags=["Inbox Webhooks"])
public_router = APIRouter(prefix="/public/conversations", tags=["Inbox Public"])


def _audit(
    session: Session,
    ctx: TenantContext,
    request: Request,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict | None = None,
) -> None:
    session.add(
        AuditLog(
            organization_id=ctx.org_id,
            user_id=ctx.user.id if ctx.user else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details or {},
            ip_address=request.client.host if request.client else None,
        )
    )


def _conversation_or_404(session: Session, ctx: TenantContext, conversation_id: str) -> Conversation:
    try:
        return service.get_conversation(session, ctx.organization, conversation_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


def _validate_assignee(session: Session, ctx: TenantContext, assignee_id: str | None) -> None:
    if not assignee_id:
        return
    member = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == ctx.org_id,
            OrganizationMember.user_id == assignee_id,
            OrganizationMember.status == "active",
        )
    )
    if member is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Assignee is not an active member of this organization."
        )


# -------------------------------- metrics ---------------------------------


@router.get("/metrics")
def inbox_metrics(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return service.inbox_metrics(session, ctx.organization)


@router.get("/channels/capabilities")
def list_channel_capabilities(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Explicitly exposes only capabilities supported by each authorized channel integration."""
    accounts = session.scalars(
        select(ConversationAccount).where(ConversationAccount.organization_id == ctx.org_id)
    ).all()
    connected_channels = {a.channel for a in accounts if a.status == "connected"}
    # LinkedIn connects via OAuth (not a ConversationAccount), so check both.
    linkedin_oauth = session.scalar(
        select(OAuthConnection).where(
            OAuthConnection.organization_id == ctx.org_id,
            OAuthConnection.provider == "linkedin",
            OAuthConnection.status == "connected",
        ).limit(1)
    )
    linkedin_connected = "linkedin" in connected_channels or linkedin_oauth is not None
    accounts_by_channel: dict[str, list[dict]] = {}
    for account in accounts:
        if account.status == "connected":
            accounts_by_channel.setdefault(account.channel, []).append({
                "sender_id": account.sender_id,
                "display_name": account.display_name,
                "provider": account.provider,
            })
    return {
        "channels": [
            {
                "channel": "whatsapp",
                "connected": "whatsapp" in connected_channels,
                "capabilities": ["templates", "interactive_buttons", "media", "two_way_reply", "opt_out"],
                "accounts": accounts_by_channel.get("whatsapp", []),
            },
            {
                "channel": "email",
                "connected": True,
                "capabilities": ["html_body", "attachments", "threading", "two_way_reply", "unsubscribe"],
                "accounts": [],
            },
            {
                "channel": "sms",
                "connected": "sms" in connected_channels,
                "capabilities": ["plain_text", "two_way_reply", "opt_out"],
                "accounts": accounts_by_channel.get("sms", []),
            },
            {
                "channel": "instagram",
                "connected": "instagram" in connected_channels,
                "capabilities": ["direct_reply", "media_when_authorized"] if "instagram" in connected_channels else [],
                "note": "Provisions automatically via Meta OAuth (Settings → Integrations → Meta).",
            },
            {
                "channel": "messenger",
                "connected": "messenger" in connected_channels,
                "capabilities": ["direct_reply", "quick_replies_when_authorized"] if "messenger" in connected_channels else [],
                "note": "Provisions automatically via Meta OAuth — one account per Facebook Page.",
            },
            {
                "channel": "linkedin",
                "connected": linkedin_connected,
                "capabilities": (
                    ["share_posts", "organization_posts", "member_profile_lookup", "internal_notes"]
                    if linkedin_connected else []
                ),
                "note": (
                    "LinkedIn OAuth connected. Member/org posting via /api/linkedin/posts; "
                    "1:1 messaging requires LinkedIn's restricted Sales Navigator partner API."
                    if linkedin_connected else
                    "Requires LinkedIn OAuth connection (Settings → Integrations → LinkedIn)."
                ),
            },
        ]
    }


@router.get("/sla-summary")
def get_inbox_sla_summary(
    sla_hours: int = Query(default=4, ge=1, le=72),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Monitors open/pending inbox conversations for SLA breaches."""
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(timezone.utc) - timedelta(hours=sla_hours)
    open_convs = session.scalars(
        select(Conversation).where(
            Conversation.organization_id == ctx.org_id,
            Conversation.status.in_(["open", "pending"]),
        )
    ).all()
    breached = []
    for c in open_convs:
        ts = c.updated_at or c.created_at
        if ts:
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts < cutoff:
                breached.append({"conversation_id": c.id, "channel": c.channel, "subject": c.subject})
    return {
        "sla_hours": sla_hours,
        "open_count": len(open_convs),
        "breached_count": len(breached),
        "breached_conversations": breached[:20],
    }


# ------------------------------ conversations -----------------------------


@router.get("")
def list_conversations(
    channel: str | None = None,
    conversation_status: str | None = Query(default=None, alias="status"),
    assignee_id: str | None = None,
    unassigned: bool = False,
    query: str | None = None,
    limit: int = Query(default=100, ge=1, le=300),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return service.list_conversations(
        session,
        ctx.organization,
        channel=channel,
        status_filter=conversation_status,
        assignee_id=assignee_id,
        unassigned=unassigned,
        query=query,
        limit=limit,
    )


@router.get("/list")
def list_conversations_filtered(
    view: str = "all",
    channel: str | None = None,
    conversation_status: str | None = Query(default=None, alias="status"),
    assignee_id: str | None = None,
    unassigned: bool = False,
    priority: str | None = None,
    tag: str | None = None,
    team: str | None = None,
    query: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sla_hours: int = Query(default=4, ge=1, le=168),
    sort: str = "last_message_at",
    order: str = "desc",
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Server-side filtered, sorted and paginated inbox with per-view counts."""
    if view not in service.INBOX_VIEWS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unknown inbox view '{view}'.")
    me_id = ctx.user.id if ctx.user else None
    result = service.list_conversations_page(
        session, ctx.organization,
        view=view, channel=channel, status_filter=conversation_status,
        assignee_id=assignee_id, unassigned=unassigned, priority=priority,
        tag=tag, team=team, query=query, date_from=date_from, date_to=date_to,
        sla_hours=sla_hours, me_id=me_id, sort=sort, order=order,
        page=page, limit=limit,
    )
    counts = service.inbox_filter_counts(
        session, ctx.organization,
        channel=channel, assignee_id=assignee_id, unassigned=unassigned,
        priority=priority, tag=tag, team=team, query=query,
        date_from=date_from, date_to=date_to, sla_hours=sla_hours,
        me_id=me_id,
    )
    result["counts"] = counts
    return result


@router.get("/filter-counts")
def get_inbox_filter_counts(
    channel: str | None = None,
    assignee_id: str | None = None,
    unassigned: bool = False,
    priority: str | None = None,
    tag: str | None = None,
    team: str | None = None,
    query: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sla_hours: int = Query(default=4, ge=1, le=168),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return service.inbox_filter_counts(
        session, ctx.organization,
        channel=channel, assignee_id=assignee_id, unassigned=unassigned,
        priority=priority, tag=tag, team=team, query=query,
        date_from=date_from, date_to=date_to, sla_hours=sla_hours,
        me_id=ctx.user.id if ctx.user else None,
    )


@router.post("/bulk")
def bulk_conversation_action(
    data: ConversationBulkRequest,
    request: Request,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    if data.assignee_id:
        _validate_assignee(session, ctx, data.assignee_id)
    try:
        result = service.bulk_update_conversations(
            session, ctx.organization, data.conversation_ids, data.action,
            assignee_id=data.assignee_id, snoozed_until=data.snoozed_until,
            priority=data.priority, team=data.team, tag=data.tag,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _audit(
        session, ctx, request, "conversation_bulk_action", "conversation", ",".join(result["ids"])[:500],
        {"action": data.action, "updated": result["updated"]},
    )
    session.commit()
    return result


@router.post("", status_code=201)
def create_conversation(
    data: ConversationCreate,
    request: Request,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    lead = None
    if data.lead_id:
        lead = session.get(Lead, data.lead_id)
        if not lead or lead.organization_id != ctx.org_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead not found.")
    _validate_assignee(session, ctx, data.assignee_id)
    conversation = service.create_conversation(
        session,
        ctx.organization,
        channel=data.channel,
        lead_id=data.lead_id,
        subject=data.subject,
        assignee_id=data.assignee_id or (ctx.user.id if ctx.user else None),
        priority=data.priority,
        tags=data.tags,
        team=data.team,
    )
    _audit(
        session, ctx, request, "conversation_created", "conversation", conversation.id,
        {"channel": conversation.channel},
    )
    session.commit()
    return service.conversation_detail(session, conversation)


class ForChannelRequest(BaseModel):
    channel: str = Field(min_length=1, max_length=20)
    lead_id: str


@router.post("/for-channel")
def conversation_for_channel(
    data: ForChannelRequest,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Find-or-create the active conversation for a lead on a channel —
    used by the unified composer when switching channels."""
    lead = session.get(Lead, data.lead_id)
    if not lead or lead.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead not found.")
    try:
        conv = service.conversation_for_channel(
            session, ctx.organization, channel=data.channel,
            lead_id=data.lead_id,
            user_id=ctx.user.id if ctx.user else None)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    session.commit()
    return service.conversation_detail(session, conv)


@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    conversation = _conversation_or_404(session, ctx, conversation_id)
    return service.conversation_detail(session, conversation)


@router.patch("/{conversation_id}")
def update_conversation(
    conversation_id: str,
    data: ConversationUpdate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    conversation = _conversation_or_404(session, ctx, conversation_id)
    values = data.model_dump(exclude_unset=True)
    if "assignee_id" in values:
        _validate_assignee(session, ctx, values["assignee_id"])
        conversation.assignee_id = values["assignee_id"]
    if values.get("status"):
        conversation.status = values["status"]
        if values["status"] == "resolved":
            from app.auth.models import now

            conversation.resolved_at = now()
        else:
            conversation.resolved_at = None
    if values.get("priority"):
        conversation.priority = values["priority"]
    if "team" in values:
        conversation.team = values["team"]
    if values.get("tags") is not None:
        conversation.tags = values["tags"]
    if "snoozed_until" in values:
        conversation.snoozed_until = values["snoozed_until"]
    if values.get("status") == "snoozed" and conversation.snoozed_until is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "snoozed_until is required to snooze a conversation.")
    if values.get("status") in ("open", "resolved"):
        conversation.snoozed_until = None
    session.commit()
    return service.conversation_detail(session, conversation)


@router.post("/{conversation_id}/snooze")
def snooze_conversation(
    conversation_id: str,
    data: ConversationSnoozeRequest,
    request: Request,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    conversation = _conversation_or_404(session, ctx, conversation_id)
    conversation.status = "snoozed"
    conversation.snoozed_until = data.snoozed_until
    conversation.resolved_at = None
    _audit(session, ctx, request, "conversation_snoozed", "conversation", conversation.id,
           {"snoozed_until": data.snoozed_until.isoformat()})
    session.commit()
    return service.conversation_detail(session, conversation)


@router.post("/{conversation_id}/unread")
def mark_unread(
    conversation_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    conversation = _conversation_or_404(session, ctx, conversation_id)
    conversation.unread_count = max(1, conversation.unread_count or 0)
    session.commit()
    return {"id": conversation.id, "unread_count": conversation.unread_count}


@router.post("/{conversation_id}/read")
def mark_read(
    conversation_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    conversation = _conversation_or_404(session, ctx, conversation_id)
    conversation.unread_count = 0
    session.commit()
    return {"id": conversation.id, "unread_count": 0}


@router.post("/{conversation_id}/messages", status_code=201)
def reply(
    conversation_id: str,
    data: ReplyRequest,
    request: Request,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    conversation = _conversation_or_404(session, ctx, conversation_id)
    try:
        message = service.send_outbound(
            session,
            ctx.organization,
            conversation,
            body=data.body,
            user_id=ctx.user.id if ctx.user else None,
            subject=data.subject,
            template_name=data.template_name,
            template_language=data.template_language,
            template_components=data.template_components,
            cc=data.cc,
            bcc=data.bcc,
            attachment_ids=data.attachment_ids,
            reply_mode=data.reply_mode,
            forward_to=data.forward_to,
            interactive_buttons=data.interactive_buttons,
            body_format=data.body_format,
        )
    except SendingDisabled as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ChannelNotConfigured as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ConsentBlocked as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    _audit(
        session, ctx, request, "conversation_message_sent", "conversation", conversation.id,
        {"channel": conversation.channel, "message_id": message.id},
    )
    session.commit()
    return service.serialize_message(message)


@router.post("/{conversation_id}/draft")
def ai_draft_reply(
    conversation_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """AI-assisted reply draft grounded in the recent thread. The agent
    always reviews/edits before sending — nothing is dispatched."""
    conversation = _conversation_or_404(session, ctx, conversation_id)
    messages = session.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation.id)
        .order_by(ConversationMessage.created_at.desc())
        .limit(12)
    ).all()
    thread = [
        {"direction": m.direction, "channel": m.channel,
         "body": (m.body or "")[:1000]}
        for m in reversed(messages)
    ]
    try:
        from app.ai.service import converse_json
        result = converse_json(
            "You are drafting a reply for a sales/support agent. "
            "Write a concise, professional reply in the same language as "
            "the customer. Do not invent facts, prices or commitments. "
            "Respond with JSON: {\"body\": \"<reply text>\"}.",
            {"channel": conversation.channel,
             "subject": conversation.subject,
             "thread": thread},
            org_id=ctx.organization_id)
        body = ""
        if isinstance(result, dict):
            body = str(result.get("body") or result.get("draft") or "")
        elif isinstance(result, str):
            body = result
    except Exception as exc:
        logger.warning("AI draft failed for conversation %s: %s",
                       conversation.id, exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                            "AI drafting is unavailable right now.") from exc
    return {"body": body[:8000]}


@router.post("/{conversation_id}/notes", status_code=201)
def add_note(
    conversation_id: str,
    data: NoteRequest,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    conversation = _conversation_or_404(session, ctx, conversation_id)
    message = service.record_note(
        session, conversation, body=data.body, user_id=ctx.user.id if ctx.user else None
    )
    return service.serialize_message(message)


# ------------------------------- accounts ---------------------------------


@router.get("/accounts/list")
def list_accounts(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return [service.serialize_account(item) for item in service.list_accounts(session, ctx.organization)]


@router.post("/accounts", status_code=201)
def create_account(
    data: AccountCreate,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    if not settings.conversation_send_enabled:
        # Accounts may be prepared before sending is switched on.
        logger.info("Creating messaging account while outbound messaging is disabled.")
    try:
        account = service.upsert_account(
            session,
            ctx.organization,
            channel=data.channel,
            provider=data.provider,
            sender_id=data.sender_id,
            display_name=data.display_name,
            credentials=data.credentials,
            config=data.config,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _audit(
        session, ctx, request, "messaging_account_saved", "conversation_account", account.id,
        {"channel": account.channel, "provider": account.provider},
    )
    session.commit()
    return service.serialize_account(account)


@router.delete("/accounts/{account_id}", status_code=204)
def delete_account(
    account_id: str,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    target = session.scalar(
        select(ConversationAccount).where(
            ConversationAccount.id == account_id,
            ConversationAccount.organization_id == ctx.org_id,
        )
    )
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Messaging account not found.")
    service.delete_account(session, target)
    return None


# -------------------------------- consent ---------------------------------


@router.get("/consent/list")
def list_consent(
    channel: str | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return service.list_consent(session, ctx.organization, channel)


@router.post("/consent", status_code=201)
def record_consent(
    data: ConsentRequest,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        record = service.set_consent(
            session,
            ctx.organization,
            channel=data.channel,
            address=data.address,
            status=data.status,
            source=data.source or "manual",
            lead_id=data.lead_id,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _audit(
        session, ctx, request, "consent_recorded", "channel_consent", record.id,
        {"channel": record.channel, "status": record.status},
    )
    session.commit()
    return {
        "id": record.id,
        "channel": record.channel,
        "address": record.address,
        "status": record.status,
        "source": record.source,
    }


@router.post("/{conversation_id}/opt-out-link")
def opt_out_link(
    conversation_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Signed unsubscribe URL for the recipient of this conversation."""
    conversation = _conversation_or_404(session, ctx, conversation_id)
    lead = session.get(Lead, conversation.lead_id) if conversation.lead_id else None
    if lead is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Conversation has no linked lead.")
    address = lead.email if conversation.channel == "email" else lead.phone
    if not address:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "The linked lead has no address for this channel."
        )
    token = service.consent_token(ctx.organization, conversation.channel, address)
    base = (settings.public_base_url or "http://localhost:8000").rstrip("/")
    return {
        "channel": conversation.channel,
        "address": address,
        "url": f"{base}/api/public/conversations/opt-out?token={token}",
    }


@router.post("/{conversation_id}/merge")
def merge_conversations(
    conversation_id: str,
    payload: dict,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Merges another tenant conversation's messages into this conversation for unified customer identity."""
    source_id = str(payload.get("source_conversation_id") or "").strip()
    if not source_id or source_id == conversation_id:
        raise HTTPException(status_code=400, detail="Valid distinct source_conversation_id is required.")

    target = session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.organization_id == ctx.org_id
        )
    )
    source = session.scalar(
        select(Conversation).where(
            Conversation.id == source_id, Conversation.organization_id == ctx.org_id
        )
    )
    if not target or not source:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    msgs = session.scalars(
        select(ConversationMessage).where(ConversationMessage.conversation_id == source.id)
    ).all()
    for m in msgs:
        m.conversation_id = target.id
    source.status = "resolved"
    session.commit()
    return {"merged_into": target.id, "source_id": source.id, "moved_messages": len(msgs)}


@public_router.get("/opt-out")
def public_opt_out(token: str = Query(min_length=10, max_length=2000)):
    """One-click unsubscribe; no login required and no address echo beyond the channel."""
    from app.database import SessionLocal

    session = SessionLocal()
    try:
        record = service.consent_from_token(session, token)
        return {
            "status": record.status,
            "channel": record.channel,
            "message": "You will not receive further messages on this channel.",
        }
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    finally:
        session.close()


# -------------------------------- webhooks --------------------------------


@webhook_router.get("/whatsapp")
def whatsapp_verification(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    if hub_mode != "subscribe" or not service.verify_meta_verify_token(hub_verify_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Verification failed.")
    return int(hub_challenge) if hub_challenge and hub_challenge.isdigit() else hub_challenge


@webhook_router.post("/whatsapp")
async def whatsapp_webhook(request: Request, session: Session = Depends(get_db)):
    raw = await request.body()
    if not service.verify_meta_signature(raw, request.headers.get("x-hub-signature-256")):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid webhook signature.")
    try:
        payload = json.loads(raw or b"{}")
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid JSON body.")

    stored = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value") or {}
            metadata = value.get("metadata") or {}
            phone_number_id = metadata.get("phone_number_id")
            if not phone_number_id:
                continue
            account = session.scalar(
                select(ConversationAccount).where(
                    ConversationAccount.channel == "whatsapp",
                    ConversationAccount.sender_id == phone_number_id,
                )
            )
            if account is None:
                logger.warning("WhatsApp delivery for unknown phone number id %s", phone_number_id)
                continue
            organization = session.get(Organization, account.organization_id)
            if organization is None:
                continue

            for message in value.get("messages", []):
                inbound = _extract_whatsapp_inbound(message)
                if inbound is None:
                    continue
                service.ingest_inbound(
                    session,
                    organization,
                    channel="whatsapp",
                    sender_address=str(message.get("from")),
                    body=inbound["body"],
                    external_id=str(message.get("id") or "") or None,
                    external_thread_id=str(message.get("from")),
                    provider_payload=message,
                )
                stored += 1

            for delivery in value.get("statuses", []):
                external_id = delivery.get("id")
                if not external_id:
                    continue
                record = session.scalar(
                    select(ConversationMessage).where(
                        ConversationMessage.organization_id == organization.id,
                        ConversationMessage.external_id == str(external_id),
                    )
                )
                if not record:
                    continue
                status_value = str(delivery.get("status") or "")
                if status_value:
                    record.status = status_value[:20]
                # Meta reports failures inside statuses[].errors[] — surface
                # them on the message instead of silently keeping "sent".
                errors = delivery.get("errors") or []
                if errors:
                    first = errors[0] if isinstance(errors[0], dict) else {}
                    code = first.get("code")
                    title = first.get("title") or first.get("message") or "delivery failed"
                    record.status = "failed"
                    record.error = f"Meta {code}: {title}"[:1000] if code else str(title)[:1000]
                session.commit()
    return {"status": "ok", "stored": stored}


def _extract_whatsapp_inbound(message: dict) -> dict | None:
    """Normalize every Cloud API inbound message type to stored text.

    Media/location/contacts keep their structured payload in
    ``provider_payload`` (stored verbatim); ``body`` gets a readable
    placeholder or caption so the inbox stays usable without media rendering.
    """
    msg_type = message.get("type") or "text"
    block = message.get(msg_type) or {}
    if msg_type == "contacts" and isinstance(block, list):
        # Cloud API puts the contact array directly on message.contacts.
        contacts = block
        names = []
        for c in contacts[:5]:
            name = ((c.get("name") or {}).get("formatted_name")
                    or (c.get("name") or {}).get("first_name") or "")
            if name:
                names.append(name)
        body = "Shared contact" + (": " + ", ".join(names) if names else "")
        return {"body": body}

    if msg_type == "text":
        body = (block.get("body") or "").strip()
        return {"body": body} if body else None

    if msg_type == "interactive":
        interactive = block or {}
        itype = interactive.get("type")
        if itype == "button_reply":
            reply = interactive.get("button_reply") or {}
            body = (reply.get("title") or "").strip()
        elif itype == "list_reply":
            reply = interactive.get("list_reply") or {}
            body = (reply.get("title") or reply.get("description") or "").strip()
        elif itype == "nfm_reply":
            body = "Submitted a form response."
        else:
            body = ""
        return {"body": body or "[interactive message]"}

    if msg_type == "button":
        body = ((block.get("text") or "")).strip()
        return {"body": body or "[button reply]"}

    if msg_type in ("image", "document", "video", "audio", "sticker"):
        caption = (block.get("caption") or "").strip()
        label = {"image": "Photo", "document": "Document", "video": "Video",
                 "audio": "Voice message", "sticker": "Sticker"}[msg_type]
        body = caption or f"[{label}]"
        return {"body": body}

    if msg_type == "location":
        name = (block.get("name") or "").strip()
        address = (block.get("address") or "").strip()
        coords = f"({block.get('latitude')}, {block.get('longitude')})"
        parts = [p for p in (name, address, coords) if p]
        return {"body": "Shared location: " + " — ".join(parts)}

    if msg_type == "contacts":
        # Nested variant (some payloads wrap the array under "contacts").
        contacts = block.get("contacts") or [] if isinstance(block, dict) else []
        names = []
        for c in contacts[:5]:
            name = ((c.get("name") or {}).get("formatted_name")
                    or (c.get("name") or {}).get("first_name") or "")
            if name:
                names.append(name)
        body = "Shared contact" + (": " + ", ".join(names) if names else "")
        return {"body": body}

    if msg_type == "reaction":
        emoji = (block.get("emoji") or "").strip()
        return {"body": f"Reacted {emoji}" if emoji else "[reaction]"}

    if msg_type == "order":
        return {"body": "[order message]"}

    if msg_type == "system":
        body = ((block.get("body") or "")).strip()
        return {"body": body or "[system message]"}

    # Unknown/future types: keep a placeholder so the conversation timeline
    # shows something arrived; raw payload remains in provider_payload.
    return {"body": f"[{msg_type} message]"}


# ---------------------- Messenger & Instagram webhooks ---------------------


def _meta_channel_for_object(value: str | None) -> str | None:
    return {"page": "messenger", "instagram": "instagram"}.get(str(value or "").lower())


def _extract_meta_inbound(messaging: dict) -> dict | None:
    """Normalize a Messenger/Instagram messaging event into stored text."""
    message = messaging.get("message")
    if isinstance(message, dict):
        if message.get("is_echo"):
            # Our own outbound message echoed back by Meta — never ingest as inbound.
            return None
        text = (message.get("text") or "").strip()
        attachments = message.get("attachments") or []
        if attachments and isinstance(attachments, list):
            kinds = []
            for att in attachments[:5]:
                if not isinstance(att, dict):
                    continue
                kind = str((att.get("type") or "file")).strip().lower()
                kinds.append(kind)
            label = ", ".join(dict.fromkeys(kinds)) or "file"
            placeholder = f"[{label} attachment]"
            body = f"{text}\n{placeholder}".strip() if text else placeholder
        else:
            body = text
        if not body:
            body = "[message]"
        return {
            "body": body[:8000],
            "external_id": str(message.get("mid") or "") or None,
            "provider_payload": messaging,
        }
    postback = messaging.get("postback")
    if isinstance(postback, dict):
        title = (postback.get("title") or "").strip()
        payload = (postback.get("payload") or "").strip()
        body = title or payload or "[postback]"
        return {
            "body": body[:8000],
            "external_id": str(postback.get("mid") or "") or None,
            "provider_payload": messaging,
        }
    return None


def _meta_event_timestamp_ms(messaging: dict) -> int | None:
    raw = messaging.get("timestamp")
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


async def process_meta_messaging_webhook(request: Request, session: Session) -> dict:
    """Process inbound Messenger and Instagram events.

    Called by the shared ``POST /public/webhooks/meta`` endpoint after the
    signature is verified (the same Meta app delivers Lead Ads, Messenger and
    Instagram events). The organization is resolved only from the connected
    ConversationAccount whose Page / Instagram id matches the trusted payload
    recipient, never from an arbitrary request parameter.
    """
    raw = await request.body()
    if not service.verify_meta_signature(raw, request.headers.get("x-hub-signature-256"), session=session):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid webhook signature.")
    try:
        payload = json.loads(raw or b"{}")
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid JSON body.")

    channel = _meta_channel_for_object(payload.get("object"))
    if channel is None:
        return {"status": "ignored", "stored": 0, "reason": "unsupported_object"}

    stored = 0
    updated = 0
    for entry in payload.get("entry", []) or []:
        entry_id = str(entry.get("id") or "")
        for messaging in entry.get("messaging", []) or []:
            if not isinstance(messaging, dict):
                continue
            sender = messaging.get("sender") or {}
            recipient = messaging.get("recipient") or {}
            sender_id = str(sender.get("id") or "").strip()
            recipient_id = str(recipient.get("id") or "").strip()
            target_id = recipient_id or entry_id
            if not target_id or not sender_id:
                continue
            if entry_id and recipient_id and entry_id != recipient_id:
                logger.warning("Meta %s webhook entry/recipient mismatch; ignored", channel)
                continue
            account = session.scalar(
                select(ConversationAccount).where(
                    ConversationAccount.channel == channel,
                    ConversationAccount.sender_id == target_id,
                )
            )
            if account is None or account.status != "connected":
                logger.warning("Meta %s webhook for unknown or inactive account %s", channel, target_id)
                continue
            organization = session.get(Organization, account.organization_id)
            if organization is None:
                continue

            inbound = _extract_meta_inbound(messaging)
            if inbound is not None:
                _, _msg, created = service.ingest_inbound(
                    session,
                    organization,
                    channel=channel,
                    sender_address=sender_id,
                    body=inbound["body"],
                    external_id=inbound["external_id"],
                    external_thread_id=sender_id,
                    provider_payload=inbound["provider_payload"],
                )
                if created:
                    stored += 1
                continue

            delivery = messaging.get("delivery")
            if isinstance(delivery, dict):
                mids = [str(m) for m in (delivery.get("mids") or []) if m]
                if mids:
                    rows = session.scalars(
                        select(ConversationMessage).where(
                            ConversationMessage.organization_id == organization.id,
                            ConversationMessage.external_id.in_(mids),
                        )
                    ).all()
                    for row in rows:
                        if row.status in ("queued", "sent"):
                            row.status = "delivered"
                            updated += 1
                    session.commit()
                continue

            read = messaging.get("read")
            if isinstance(read, dict):
                watermark = read.get("watermark")
                conversation = session.scalar(
                    select(Conversation).where(
                        Conversation.organization_id == organization.id,
                        Conversation.channel == channel,
                        Conversation.external_thread_id == sender_id,
                    )
                )
                if conversation is not None and watermark:
                    from datetime import datetime, timezone
                    try:
                        cutoff = datetime.fromtimestamp(int(watermark) / 1000, tz=timezone.utc)
                    except (TypeError, ValueError, OSError):
                        cutoff = None
                    rows = session.scalars(
                        select(ConversationMessage).where(
                            ConversationMessage.conversation_id == conversation.id,
                            ConversationMessage.direction == "outbound",
                            ConversationMessage.status.in_(["sent", "delivered"]),
                        )
                    ).all()
                    for row in rows:
                        created_at = row.created_at
                        if created_at is not None and created_at.tzinfo is None:
                            created_at = created_at.replace(tzinfo=timezone.utc)
                        if cutoff is None or created_at is None or created_at <= cutoff:
                            row.status = "read"
                            updated += 1
                    session.commit()
                continue
    return {"status": "ok", "stored": stored, "updated": updated}


@webhook_router.post("/sms")
def sms_webhook(data: SmsInboundWebhook, session: Session = Depends(get_db)):
    if not service.verify_sms_key(data.key):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid SMS webhook key.")

    account = session.scalar(
        select(ConversationAccount).where(
            ConversationAccount.channel == "sms",
            ConversationAccount.sender_id == (data.to_number or ""),
        )
    )
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No SMS account matches this number.")
    organization = session.get(Organization, account.organization_id)
    if organization is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found.")

    conversation, message, created = service.ingest_inbound(
        session,
        organization,
        channel="sms",
        sender_address=data.from_number,
        body=data.body,
        external_id=data.provider_message_id,
        external_thread_id=data.from_number,
        provider_payload=data.model_dump(),
    )
    return {"status": "created" if created else "duplicate", "conversation_id": conversation.id}
