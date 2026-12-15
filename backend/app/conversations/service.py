"""Conversation threading, consent, outbound sending and inbox metrics.

Rules enforced here:

* every query is scoped by ``organization_id``;
* inbound messages are always stored, outbound messages require consent and an
  explicit deployment kill switch;
* email reuses the existing OAuth mailbox sender instead of a second mail path;
* WhatsApp/SMS credentials stay encrypted and never reach a response;
* messages are idempotent per provider message id.
"""

import hmac
import json
import logging

from sqlalchemy import String, and_, case, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.advertising.service import verify_meta_signature, verify_meta_verify_token
from app.auth.models import OAuthConnection, Organization
from app.auth.security import decrypt_token, encrypt_token
from app.config import settings
from app.conversations.models import (
    VALID_CHANNELS,
    ChannelConsent,
    Conversation,
    ConversationAccount,
    ConversationMessage,
    now,
)
from app.conversations.providers import (
    ChannelNotConfigured,
    MetaMessagingClient,
    ProviderError,
    SendingDisabled,
    SmsClient,
    WhatsAppApiError,
    WhatsAppClient,
    whatsapp_error_kind,
)
from app.email_sender import EmailSendError, send_email_via_account
from app.models import Lead

logger = logging.getLogger(__name__)


class ConsentBlocked(RuntimeError):
    """The contact opted out of this channel."""


def verify_sms_key(key: str | None) -> bool:
    """Shared-secret check for the inbound SMS webhook."""
    expected = settings.sms_inbound_webhook_key
    return bool(expected and key and hmac.compare_digest(expected, key))


def normalize_address(channel: str, value: str | None) -> str:
    if not value:
        return ""
    cleaned = value.strip()
    if channel in ("email", "instagram", "linkedin"):
        return cleaned.lower()
    return "".join(ch for ch in cleaned if ch.isdigit() or ch == "+")


# ------------------------------- serializers ------------------------------


def serialize_account(account: ConversationAccount) -> dict:
    return {
        "id": account.id,
        "channel": account.channel,
        "provider": account.provider,
        "display_name": account.display_name,
        "sender_id": account.sender_id,
        "status": account.status,
        "has_credentials": bool(account.credentials_encrypted),
        "config": {
            key: value
            for key, value in (account.config or {}).items()
            if key in {"endpoint", "sender_id", "auth_header", "extra"}
        },
        "last_error": account.last_error,
        "last_used_at": account.last_used_at,
        "created_at": account.created_at,
    }


def serialize_message(message: ConversationMessage) -> dict:
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "direction": message.direction,
        "channel": message.channel,
        "is_bot_draft": message.direction == "note" and (message.provider_payload or {}).get("origin") == "pulseflow",
        "author_user_id": message.author_user_id,
        "subject": message.subject,
        "body": message.body,
        "status": message.status,
        "external_id": message.external_id,
        "error": message.error,
        "sent_at": message.sent_at,
        "created_at": message.created_at,
    }


def serialize_conversation(
    conversation: Conversation, lead: Lead | None = None, last_message: ConversationMessage | None = None
) -> dict:
    return {
        "id": conversation.id,
        "channel": conversation.channel,
        "subject": conversation.subject,
        "lead_id": conversation.lead_id,
        "lead_name": (lead.company_name if lead else None),
        "lead_email": (lead.email if lead else None),
        "lead_phone": (lead.phone if lead else None),
        "lead_lifecycle_stage": (lead.lifecycle_stage if lead else None),
        "lead_qualification_status": (lead.qualification_status if lead else None),
        "lead_score": (lead.score if lead else None),
        "lead_industry": (lead.industry if lead else None),
        "lead_location": (lead.location if lead else None),
        "lead_designation": (lead.designation if lead else None),
        "lead_domain": (lead.domain if lead else None),
        "contact_id": conversation.contact_id,
        "assignee_id": conversation.assignee_id,
        "team": conversation.team,
        "status": conversation.status,
        "priority": conversation.priority,
        "tags": conversation.tags or [],
        "unread_count": conversation.unread_count,
        "first_response_at": conversation.first_response_at,
        "last_message_at": conversation.last_message_at,
        "resolved_at": conversation.resolved_at,
        "snoozed_until": conversation.snoozed_until,
        "preview": (last_message.body[:180] if last_message else None),
        "preview_direction": (last_message.direction if last_message else None),
    }


# -------------------------------- accounts --------------------------------


def list_accounts(session: Session, organization: Organization) -> list[ConversationAccount]:
    return list(
        session.scalars(
            select(ConversationAccount)
            .where(ConversationAccount.organization_id == organization.id)
            .order_by(ConversationAccount.created_at.desc())
        ).all()
    )


def upsert_account(
    session: Session,
    organization: Organization,
    *,
    channel: str,
    provider: str,
    sender_id: str | None,
    display_name: str | None = None,
    credentials: dict | None = None,
    config: dict | None = None,
) -> ConversationAccount:
    if channel not in ("whatsapp", "sms", "messenger", "instagram", "linkedin"):
        raise ValueError("Messaging accounts exist for WhatsApp, SMS, Messenger, Instagram and LinkedIn.")
    account = session.scalar(
        select(ConversationAccount).where(
            ConversationAccount.organization_id == organization.id,
            ConversationAccount.channel == channel,
            ConversationAccount.sender_id == sender_id,
        )
    )
    if account is None:
        account = ConversationAccount(
            organization_id=organization.id,
            channel=channel,
            provider=provider,
            sender_id=sender_id,
        )
        session.add(account)
    account.provider = provider
    account.display_name = display_name or account.display_name
    if credentials is not None:
        account.credentials_encrypted = encrypt_token(json.dumps(credentials)) if credentials else None
    if config is not None:
        account.config = {**(account.config or {}), **config}
    account.status = "connected" if account.credentials_encrypted else "pending_credentials"
    account.last_error = None
    session.commit()
    session.refresh(account)
    return account


def account_credentials(account: ConversationAccount) -> dict:
    if not account.credentials_encrypted:
        return {}
    try:
        return json.loads(decrypt_token(account.credentials_encrypted))
    except (ValueError, TypeError):  # pragma: no cover - corrupt ciphertext
        logger.warning("Could not decrypt conversation account %s credentials", account.id)
        return {}


def delete_account(session: Session, account: ConversationAccount) -> None:
    session.delete(account)
    session.commit()


# --------------------------------- consent --------------------------------


def get_consent(session: Session, organization: Organization, channel: str, address: str) -> str | None:
    record = session.scalar(
        select(ChannelConsent).where(
            ChannelConsent.organization_id == organization.id,
            ChannelConsent.channel == channel,
            ChannelConsent.address == address,
        )
    )
    return record.status if record else None


def set_consent(
    session: Session,
    organization: Organization,
    *,
    channel: str,
    address: str,
    status: str,
    source: str | None = None,
    lead_id: str | None = None,
) -> ChannelConsent:
    if channel not in VALID_CHANNELS:
        raise ValueError(f"Unknown channel '{channel}'.")
    if status not in ("opted_in", "opted_out"):
        raise ValueError("Consent status must be opted_in or opted_out.")
    normalised = normalize_address(channel, address)
    if not normalised:
        raise ValueError("A consent record needs an address.")

    record = session.scalar(
        select(ChannelConsent).where(
            ChannelConsent.organization_id == organization.id,
            ChannelConsent.channel == channel,
            ChannelConsent.address == normalised,
        )
    )
    if record is None:
        record = ChannelConsent(
            organization_id=organization.id,
            channel=channel,
            address=normalised,
            status=status,
        )
        session.add(record)
    record.status = status
    record.source = source or record.source
    record.lead_id = lead_id or record.lead_id
    record.updated_at = now()
    session.commit()
    session.refresh(record)
    return record


def list_consent(session: Session, organization: Organization, channel: str | None = None) -> list[dict]:
    statement = select(ChannelConsent).where(ChannelConsent.organization_id == organization.id)
    if channel:
        statement = statement.where(ChannelConsent.channel == channel)
    rows = session.scalars(statement.order_by(ChannelConsent.updated_at.desc()).limit(500)).all()
    return [
        {
            "id": row.id,
            "channel": row.channel,
            "address": row.address,
            "status": row.status,
            "source": row.source,
            "lead_id": row.lead_id,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


# ------------------------------- threading --------------------------------


def find_lead(session: Session, organization: Organization, channel: str, address: str) -> Lead | None:
    normalised = normalize_address(channel, address)
    if not normalised:
        return None
    column = Lead.email if channel == "email" else Lead.phone
    value = normalised if channel == "email" else address.strip()
    return session.scalar(
        select(Lead).where(
            Lead.organization_id == organization.id,
            column == value,
            Lead.merged_into_id.is_(None),
        )
    )


def _conversation_by_thread(
    session: Session, organization: Organization, channel: str, external_thread_id: str | None
) -> Conversation | None:
    if not external_thread_id:
        return None
    return session.scalar(
        select(Conversation).where(
            Conversation.organization_id == organization.id,
            Conversation.channel == channel,
            Conversation.external_thread_id == external_thread_id,
        )
    )


def open_conversation_for_lead(
    session: Session, organization: Organization, channel: str, lead_id: str | None
) -> Conversation | None:
    if not lead_id:
        return None
    return session.scalar(
        select(Conversation)
        .where(
            Conversation.organization_id == organization.id,
            Conversation.channel == channel,
            Conversation.lead_id == lead_id,
            Conversation.status != "resolved",
        )
        .order_by(Conversation.last_message_at.desc())
    )


def create_conversation(
    session: Session,
    organization: Organization,
    *,
    channel: str,
    lead_id: str | None = None,
    subject: str | None = None,
    external_thread_id: str | None = None,
    assignee_id: str | None = None,
    priority: str = "normal",
    tags: list | None = None,
    channel_account_id: str | None = None,
    team: str | None = None,
) -> Conversation:
    if channel not in VALID_CHANNELS:
        raise ValueError(f"Unknown channel '{channel}'.")
    conversation = Conversation(
        organization_id=organization.id,
        channel=channel,
        lead_id=lead_id,
        subject=subject,
        external_thread_id=external_thread_id,
        assignee_id=assignee_id,
        team=team,
        priority=priority,
        tags=tags or [],
        channel_account_id=channel_account_id,
    )
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return conversation


def conversation_for_channel(
    session: Session,
    organization: Organization,
    *,
    channel: str,
    lead_id: str,
    user_id: str | None = None,
) -> Conversation:
    """Find-or-create the active conversation for (lead, channel).

    Reuses the most recently active non-resolved conversation so channel
    switches in the composer don't fragment threads; creates one only when
    none exists.
    """
    if channel not in VALID_CHANNELS:
        raise ValueError(f"Unknown channel '{channel}'.")
    existing = session.scalar(
        select(Conversation)
        .where(
            Conversation.organization_id == organization.id,
            Conversation.channel == channel,
            Conversation.lead_id == lead_id,
            Conversation.status != "resolved",
        )
        .order_by(Conversation.last_message_at.desc())
        .limit(1)
    )
    if existing is not None:
        return existing
    return create_conversation(
        session, organization, channel=channel, lead_id=lead_id,
        assignee_id=user_id)


def ingest_inbound(
    session: Session,
    organization: Organization,
    *,
    channel: str,
    sender_address: str,
    body: str,
    subject: str | None = None,
    external_id: str | None = None,
    external_thread_id: str | None = None,
    provider_payload: dict | None = None,
) -> tuple[Conversation, ConversationMessage, bool]:
    """Store one inbound message. Returns (conversation, message, created)."""
    if channel not in VALID_CHANNELS:
        raise ValueError(f"Unknown channel '{channel}'.")

    conversation = _conversation_by_thread(session, organization, channel, external_thread_id)
    lead = find_lead(session, organization, channel, sender_address)
    if conversation is None:
        conversation = open_conversation_for_lead(
            session, organization, channel, lead.id if lead else None
        )
    if conversation is None:
        conversation = Conversation(
            organization_id=organization.id,
            channel=channel,
            lead_id=lead.id if lead else None,
            subject=subject,
            external_thread_id=external_thread_id,
            status="open",
        )
        session.add(conversation)
        session.flush()

    if external_id:
        existing = session.scalar(
            select(ConversationMessage).where(
                ConversationMessage.conversation_id == conversation.id,
                ConversationMessage.external_id == external_id,
            )
        )
        if existing:
            return conversation, existing, False

    message = ConversationMessage(
        organization_id=organization.id,
        conversation_id=conversation.id,
        direction="inbound",
        channel=channel,
        body=body,
        subject=subject,
        status="received",
        external_id=external_id,
        provider_payload=provider_payload or {},
    )
    session.add(message)
    conversation.last_message_at = now()
    conversation.unread_count = (conversation.unread_count or 0) + 1
    if conversation.status == "resolved":
        conversation.status = "open"
        conversation.resolved_at = None
    session.commit()
    session.refresh(conversation)
    session.refresh(message)

    consent = get_consent(session, organization, channel, normalize_address(channel, sender_address))
    if consent is None:
        set_consent(
            session,
            organization,
            channel=channel,
            address=sender_address,
            status="opted_in",
            source="inbound_message",
            lead_id=conversation.lead_id,
        )

    # Unified customer identity: resolve/link the sender's channel identity
    # and backfill the conversation's lead when a deterministic match exists.
    try:
        from app.customer import service as customer_service
        identity = customer_service.resolve_identity(
            session, organization.id, channel, sender_address,
            source="inbound_message")
        session.flush()
        if identity.lead_id and not conversation.lead_id:
            conversation.lead_id = identity.lead_id
            session.commit()
    except Exception:
        logger.exception("Identity resolution failed for %s/%s",
                         channel, sender_address[:40])

    # Domain event for automation (idempotent on external_id).
    try:
        from app.events.schemas import EventIngest
        from app.events.service import record_event
        record_event(session, organization.id, EventIngest(
            event_name="message.received",
            actor_id=sender_address,
            actor_type="contact",
            lead_id=conversation.lead_id,
            contact_id=conversation.contact_id,
            source=f"channel:{channel}",
            properties={"conversation_id": conversation.id,
                        "channel": channel},
            idempotency_key=(f"msg:{external_id}" if external_id
                             else f"msg:{conversation.id}:{message.id}"),
        ))
        session.commit()
    except Exception:
        logger.exception("Failed to record message.received event")

    return conversation, message, True


def record_note(
    session: Session, conversation: Conversation, *, body: str, user_id: str | None, bot_draft: bool = False,
) -> ConversationMessage:
    message = ConversationMessage(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        direction="note",
        channel=conversation.channel,
        author_user_id=user_id,
        body=body,
        status="note",
        provider_payload={"origin": "pulseflow"} if bot_draft else {},
    )
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


WHATSAPP_WINDOW_HOURS = 24


def _require_open_whatsapp_window(session: Session, conversation: Conversation) -> None:
    """Enforce Meta's 24h customer-service window for free-form replies.

    Free-form text is only allowed within 24h of the customer's last inbound
    message; outside it, an approved template is required.
    """
    last_inbound = session.scalar(
        select(func.max(ConversationMessage.created_at)).where(
            ConversationMessage.conversation_id == conversation.id,
            ConversationMessage.direction == "inbound",
        )
    )
    if last_inbound is None:
        # No inbound on record: let Meta decide — it rejects with 131047
        # (reengagement_required), which we already classify on the message.
        return
    if last_inbound.tzinfo is None:
        # SQLite drops timezone information on read; treat naive values as UTC.
        from datetime import timezone
        last_inbound = last_inbound.replace(tzinfo=timezone.utc)
    elapsed = now() - last_inbound
    if elapsed.total_seconds() > WHATSAPP_WINDOW_HOURS * 3600:
        raise ProviderError(
            "WhatsApp's 24-hour reply window has closed. "
            "Send an approved message template instead of free-form text."
        )


def _recipient(conversation: Conversation, lead: Lead | None) -> str:
    if lead is None:
        raise ValueError("This conversation is not linked to a lead with a reachable address.")
    if conversation.channel == "email":
        if not lead.email:
            raise ValueError("The linked lead has no email address.")
        return lead.email
    if conversation.channel in ("instagram", "linkedin", "messenger"):
        extra = lead.extra or {}
        handle = extra.get(f"{conversation.channel}_handle") or extra.get("instagram_handle") or lead.email or lead.phone or lead.company_name
        return str(handle)
    if not lead.phone:
        raise ValueError("The linked lead has no phone number.")
    return lead.phone


def _email_connection(session: Session, organization: Organization) -> OAuthConnection:
    connection = session.scalar(
        select(OAuthConnection)
        .where(
            OAuthConnection.organization_id == organization.id,
            OAuthConnection.provider.in_(["google", "microsoft"]),
            OAuthConnection.status != "disconnected",
        )
        .order_by(OAuthConnection.created_at.desc())
    )
    if connection is None:
        raise ChannelNotConfigured(
            "No Gmail or Microsoft mailbox is connected for this organization."
        )
    return connection


def _messaging_account(
    session: Session, organization: Organization, channel: str, account_id: str | None = None
) -> ConversationAccount:
    statement = select(ConversationAccount).where(
        ConversationAccount.organization_id == organization.id,
        ConversationAccount.channel == channel,
    )
    if account_id:
        statement = statement.where(ConversationAccount.id == account_id)
    account = session.scalar(statement.order_by(ConversationAccount.created_at.desc()))
    if account is None:
        raise ChannelNotConfigured(
            f"No {channel} sending account is connected for this organization."
        )
    return account


_EMAIL_ATTACHMENT_MAX_TOTAL = 8 * 1024 * 1024  # 8 MB outbound cap


def _load_outbound_attachments(session: Session, organization: Organization,
                               attachment_ids: list[str] | None):
    """Resolve uploaded EmailAttachment rows into send payloads.

    Org-scoped, complete uploads only; total size capped. Returns
    ``[{filename, content_type, content: bytes}]`` or None.
    """
    if not attachment_ids:
        return None
    from app.models import EmailAttachment
    from app.storage import StorageError, get_storage

    wanted = list(dict.fromkeys(attachment_ids))
    rows = session.scalars(select(EmailAttachment).where(
        EmailAttachment.id.in_(wanted),
        EmailAttachment.organization_id == organization.id,
        EmailAttachment.upload_status == "complete",
    )).all()
    if len(rows) != len(wanted):
        raise ValueError("One or more attachments were not found or are not fully uploaded.")
    storage = get_storage()
    out, total = [], 0
    for att in rows:
        total += att.size_bytes or 0
        if total > _EMAIL_ATTACHMENT_MAX_TOTAL:
            raise ValueError("Attachments exceed the 8 MB outbound limit.")
        try:
            data = storage.retrieve(att.storage_key)
        except StorageError as exc:
            raise ValueError(f"Attachment {att.filename_safe} is unavailable.") from exc
        out.append({"filename": att.filename_safe,
                    "content_type": att.content_type,
                    "content": data})
    return out


def _render_rich_email_html(body: str) -> str:
    """Render a small safe markdown subset into HTML for rich replies.

    Raw HTML is always escaped first. Supported: **bold**, *italic*,
    [label](https://url) links and '-' bullet lists.
    """
    import html
    import re

    escaped = html.escape(body)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", escaped)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^\s)]+)\)",
        lambda m: f'<a href="{m.group(2)}" rel="noopener noreferrer">{m.group(1)}</a>',
        escaped,
    )
    out: list[str] = []
    in_list = False
    for line in escaped.splitlines():
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{line[2:]}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"{line}<br />")
    if in_list:
        out.append("</ul>")
    return "".join(out)


def _valid_email(value: str) -> bool:
    import re

    return bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value.strip()))


def send_outbound(
    session: Session,
    organization: Organization,
    conversation: Conversation,
    *,
    body: str,
    user_id: str | None,
    subject: str | None = None,
    template_name: str | None = None,
    template_language: str | None = None,
    template_components: list | None = None,
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    attachment_ids: list[str] | None = None,
    reply_mode: str = "reply",
    forward_to: list[str] | None = None,
    interactive_buttons: list[str] | None = None,
    body_format: str = "text",
) -> ConversationMessage:
    """Send (or record, for web chat) an outbound reply."""
    if conversation.channel not in {"web_chat", "email", "whatsapp", "sms", "instagram", "messenger"}:
        raise ChannelNotConfigured("This conversation supports internal notes. Outbound replies are unavailable for its channel.")
    if organization.id != conversation.organization_id:
        raise ValueError("Conversation not found in this workspace.")
    if not settings.conversation_send_enabled:
        raise SendingDisabled(
            "Outbound messaging is disabled by configuration (CONVERSATION_SEND_ENABLED=false)."
        )
    if reply_mode not in {"reply", "reply_all", "forward"}:
        raise ValueError("Unsupported reply mode.")
    if reply_mode != "reply" and conversation.channel != "email":
        raise ValueError("Reply-all and forward are supported for email conversations only.")
    if attachment_ids and conversation.channel not in {"email", "whatsapp"}:
        raise ValueError("Attachments are supported for email replies and WhatsApp media only.")
    if attachment_ids and conversation.channel == "whatsapp" and len(attachment_ids) > 1:
        raise ValueError("WhatsApp supports one media attachment per message.")
    if conversation.channel == "whatsapp" and template_name and attachment_ids:
        raise ValueError("A WhatsApp template message cannot include a media attachment.")
    if conversation.channel == "whatsapp" and template_name and interactive_buttons:
        raise ValueError("A WhatsApp template message cannot include interactive buttons.")
    forward_targets: list[str] = []
    if reply_mode == "forward":
        forward_targets = [addr.strip() for addr in (forward_to or []) if addr and addr.strip()]
        if not forward_targets:
            raise ValueError("Forward needs at least one recipient email address.")
        if len(forward_targets) > 10:
            raise ValueError("Forward accepts at most 10 recipients.")
        invalid = [addr for addr in forward_targets if not _valid_email(addr)]
        if invalid:
            raise ValueError(f"Invalid forward recipient: {invalid[0]}")
    clean_buttons: list[str] = []
    if interactive_buttons:
        if conversation.channel != "whatsapp":
            raise ValueError("Interactive buttons are supported for WhatsApp only.")
        clean_buttons = [str(label).strip() for label in interactive_buttons]
        if not 1 <= len(clean_buttons) <= 3:
            raise ValueError("WhatsApp interactive messages need 1 to 3 buttons.")
        if any(not label or len(label) > 20 for label in clean_buttons):
            raise ValueError("Each WhatsApp button title must be 1 to 20 characters.")

    lead = session.get(Lead, conversation.lead_id) if conversation.lead_id else None
    if lead and lead.organization_id != organization.id:
        raise ValueError("Conversation contact not found in this workspace.")
    recipient = None
    if conversation.channel != "web_chat":
        if reply_mode == "forward":
            for target in forward_targets:
                consent = get_consent(session, organization, "email", normalize_address("email", target))
                if consent == "opted_out":
                    raise ConsentBlocked(f"{target} has opted out of email messages.")
        else:
            recipient = _recipient(conversation, lead)
            consent = get_consent(
                session, organization, conversation.channel, normalize_address(conversation.channel, recipient)
            )
            if consent == "opted_out":
                raise ConsentBlocked(
                    f"{recipient} has opted out of {conversation.channel} messages."
                )

    extra_payload: dict = {}
    message = ConversationMessage(
        organization_id=organization.id,
        conversation_id=conversation.id,
        direction="outbound",
        channel=conversation.channel,
        author_user_id=user_id,
        subject=subject or conversation.subject,
        body=body,
        status="queued",
    )
    session.add(message)
    session.flush()

    try:
        if conversation.channel == "email":
            connection = _email_connection(session, organization)
            email_attachments = _load_outbound_attachments(
                session, organization, attachment_ids)
            email_to = recipient or ""
            email_cc = [addr for addr in (cc or []) if addr and addr.strip()]
            base_subject = subject or conversation.subject or "Re: your enquiry"
            email_subject = base_subject
            in_reply_to = None
            references: list[str] = []
            if reply_mode == "forward":
                email_to = forward_targets[0]
                email_cc = forward_targets[1:] + email_cc
                if not base_subject.lower().startswith(("fwd:", "fw:")):
                    email_subject = f"Fwd: {base_subject}"
            else:
                prior_inbound = session.scalars(
                    select(ConversationMessage)
                    .where(
                        ConversationMessage.conversation_id == conversation.id,
                        ConversationMessage.channel == "email",
                        ConversationMessage.direction == "inbound",
                        ConversationMessage.external_id.is_not(None),
                    )
                    .order_by(ConversationMessage.created_at.desc())
                    .limit(10)
                ).all()
                ids = [m.external_id for m in reversed(prior_inbound) if m.external_id]
                if ids:
                    in_reply_to = ids[-1]
                    references = ids
            email_html = _render_rich_email_html(body) if body_format == "rich" else body.replace("\n", "<br />")
            result = send_email_via_account(
                session,
                connection,
                recipient=email_to,
                subject=email_subject[:500],
                body_html=email_html,
                body_text=body,
                cc=email_cc or None,
                bcc=bcc,
                attachments=email_attachments,
                lead_id=conversation.lead_id,
                user_id=user_id,
                org_id=organization.id,
                in_reply_to=in_reply_to,
                references=references or None,
            )
            extra_payload.update({
                "reply_mode": reply_mode,
                "in_reply_to": in_reply_to,
                "references": references,
                "thread_id": result.get("thread_id"),
                "body_format": body_format,
            })
            message.external_id = str(result.get("message_id"))[:200]
            message.status = "sent"
            message.sent_at = now()
        elif conversation.channel == "whatsapp":
            account = _messaging_account(
                session, organization, "whatsapp", conversation.channel_account_id
            )
            credentials = account_credentials(account)
            client = WhatsAppClient(account.sender_id, credentials.get("access_token"))
            wa_attachment = None
            if attachment_ids:
                loaded = _load_outbound_attachments(session, organization, attachment_ids)
                if not loaded:
                    raise ValueError("WhatsApp attachment could not be loaded.")
                wa_attachment = loaded[0]
            if template_name:
                result = client.send_template(
                    recipient or "",
                    template_name,
                    language=template_language
                    or (account.config or {}).get("template_language", "en"),
                    components=template_components,
                )
                extra_payload["message_kind"] = "template"
            elif clean_buttons:
                _require_open_whatsapp_window(session, conversation)
                interactive = {
                    "type": "button",
                    "body": {"text": body[:1024]},
                    "action": {
                        "buttons": [
                            {"type": "reply", "reply": {"id": f"qr_{idx + 1}", "title": label}}
                            for idx, label in enumerate(clean_buttons)
                        ]
                    },
                }
                result = client.send_interactive(recipient or "", interactive)
                extra_payload["message_kind"] = "interactive"
                extra_payload["buttons"] = clean_buttons
            elif wa_attachment is not None:
                _require_open_whatsapp_window(session, conversation)
                mime = wa_attachment.get("content_type") or "application/octet-stream"
                if mime in {"image/png", "image/jpeg"}:
                    media_type = "image"
                elif mime in {
                    "application/pdf",
                    "application/msword",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "application/vnd.ms-excel",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                }:
                    media_type = "document"
                else:
                    raise ValueError("WhatsApp media accepts PNG/JPEG images or PDF/Office documents.")
                media_id = client.upload_media(
                    wa_attachment["content"], mime, wa_attachment.get("filename") or "attachment"
                )
                result = client.send_media(
                    recipient or "", media_type, {"id": media_id}, caption=body[:1024]
                )
                extra_payload["message_kind"] = "media"
                extra_payload["media_type"] = media_type
            else:
                _require_open_whatsapp_window(session, conversation)
                result = client.send_text(recipient or "", body)
                extra_payload["message_kind"] = "text"
            message.external_id = result.get("message_id")
            if not message.external_id:
                raise ProviderError("WhatsApp did not return a message reference.")
            message.status = "sent"
            message.sent_at = now()
            account.last_used_at = now()
        elif conversation.channel == "sms":
            account = _messaging_account(session, organization, "sms", conversation.channel_account_id)
            credentials = account_credentials(account)
            client = SmsClient(account.config, credentials.get("api_key"))
            result = client.send(recipient or "", body)
            message.external_id = result.get("message_id")
            message.status = "sent"
            message.sent_at = now()
            account.last_used_at = now()
        elif conversation.channel in ("messenger", "instagram"):
            account = _messaging_account(
                session, organization, conversation.channel, conversation.channel_account_id
            )
            credentials = account_credentials(account)
            client = MetaMessagingClient(
                account.sender_id, credentials.get("access_token"), conversation.channel
            )
            result = client.send(recipient or "", body)
            message.external_id = result.get("message_id")
            message.status = "sent"
            message.sent_at = now()
            account.last_used_at = now()
        else:
            # Website chat: delivered by our own widget, no external transport.
            message.status = "sent"
            message.sent_at = now()
        payload_meta = {"channel": conversation.channel, **extra_payload}
        if attachment_ids and conversation.channel in {"email", "whatsapp"}:
            payload_meta["attachments"] = [
                {"id": aid} for aid in attachment_ids]
        message.provider_payload = payload_meta
    except (ChannelNotConfigured, SendingDisabled, ConsentBlocked) as exc:
        session.rollback()
        raise
    except (ProviderError, EmailSendError) as exc:
        message.status = "failed"
        kind = whatsapp_error_kind(exc)
        detail = f"{kind}: {exc}" if kind else str(exc)
        message.error = detail[:1000]
        session.commit()
        raise ProviderError(str(exc)) from exc

    conversation.last_message_at = now()
    if conversation.first_response_at is None:
        conversation.first_response_at = now()
    if conversation.status == "open":
        conversation.status = "pending"
    session.commit()
    session.refresh(message)
    return message


# -------------------------------- queries ---------------------------------


def list_conversations(
    session: Session,
    organization: Organization,
    *,
    channel: str | None = None,
    status_filter: str | None = None,
    assignee_id: str | None = None,
    unassigned: bool = False,
    query: str | None = None,
    limit: int = 100,
) -> list[dict]:
    statement = select(Conversation).where(Conversation.organization_id == organization.id)
    if channel:
        statement = statement.where(Conversation.channel == channel)
    if status_filter:
        statement = statement.where(Conversation.status == status_filter)
    if assignee_id:
        statement = statement.where(Conversation.assignee_id == assignee_id)
    if unassigned:
        statement = statement.where(Conversation.assignee_id.is_(None))
    if query and query.strip():
        like = f"%{query.strip()}%"
        statement = statement.where(
            or_(Conversation.subject.ilike(like), Conversation.team.ilike(like))
        )
    rows = session.scalars(
        statement.order_by(Conversation.last_message_at.desc()).limit(limit)
    ).all()

    payload = []
    for conversation in rows:
        lead = session.get(Lead, conversation.lead_id) if conversation.lead_id else None
        last_message = session.scalar(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation.id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(1)
        )
        payload.append(serialize_conversation(conversation, lead, last_message))
    return payload


def get_conversation(session: Session, organization: Organization, conversation_id: str) -> Conversation:
    conversation = session.get(Conversation, conversation_id)
    if not conversation or conversation.organization_id != organization.id:
        raise LookupError("Conversation not found.")
    return conversation


def conversation_detail(session: Session, conversation: Conversation, limit: int = 200) -> dict:
    lead = session.get(Lead, conversation.lead_id) if conversation.lead_id else None
    messages = session.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation.id)
        .order_by(ConversationMessage.created_at.asc())
        .limit(limit)
    ).all()
    consent = None
    lead_360 = None
    if lead:
        address = lead.email if conversation.channel == "email" else lead.phone
        if address:
            record = session.scalar(
                select(ChannelConsent).where(
                    ChannelConsent.organization_id == conversation.organization_id,
                    ChannelConsent.channel == conversation.channel,
                    ChannelConsent.address == normalize_address(conversation.channel, address),
                )
            )
            consent = record.status if record else None

        from app.models import Contact
        from app.crm.models import Opportunity, Activity, CrmTask
        contacts = list(session.scalars(select(Contact).where(Contact.lead_id == lead.id)).all())
        deals = list(session.scalars(select(Opportunity).where(Opportunity.lead_id == lead.id)).all())
        activities = list(session.scalars(select(Activity).where(Activity.lead_id == lead.id).order_by(Activity.created_at.desc()).limit(8)).all())
        tasks = list(session.scalars(select(CrmTask).where(CrmTask.lead_id == lead.id).order_by(CrmTask.status == "done", CrmTask.due_at.is_(None), CrmTask.due_at)).all())
        contact_map = {c.id: c.name for c in contacts}

        lead_360 = {
            "id": lead.id,
            "company_name": lead.company_name,
            "domain": lead.domain,
            "industry": lead.industry,
            "designation": lead.designation,
            "location": lead.location,
            "email": lead.email,
            "phone": lead.phone,
            "revenue": lead.revenue,
            "score": lead.score,
            "lifecycle_stage": lead.lifecycle_stage,
            "qualification_status": lead.qualification_status,
            "is_customer": lead.lifecycle_stage == "customer",
            "entity_type": "Customer Organization" if lead.lifecycle_stage == "customer" else "Lead Organization",
            "extra": lead.extra or {},
            "contacts": [
                {
                    "id": c.id,
                    "name": c.name,
                    "title": c.title,
                    "email": c.email,
                    "phone": getattr(c, "phone", None),
                    "department": c.department,
                    "seniority": c.seniority,
                    "linkedin_url": c.linkedin_url,
                    "is_key_decision_maker": c.is_key_decision_maker,
                    "verification_status": c.verification_status,
                    "open_followups_count": sum(1 for t in tasks if getattr(t, "contact_id", None) == c.id and t.status == "open"),
                }
                for c in contacts
            ],
            "followups": [
                {
                    "id": t.id,
                    "title": t.title,
                    "description": t.description,
                    "status": t.status,
                    "priority": t.priority,
                    "due_at": t.due_at.isoformat() if t.due_at else None,
                    "contact_id": getattr(t, "contact_id", None),
                    "contact_name": contact_map.get(getattr(t, "contact_id", None)),
                    "completed_at": t.completed_at.isoformat() if t.completed_at else None,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t in tasks
            ],
            "opportunities": [
                {
                    "id": d.id,
                    "name": d.name,
                    "stage": d.stage,
                    "amount_cents": d.amount_cents,
                    "probability": d.probability,
                    "expected_close_date": str(d.expected_close_date) if d.expected_close_date else None,
                }
                for d in deals
            ],
            "recent_activities": [
                {
                    "id": a.id,
                    "activity_type": a.activity_type,
                    "subject": a.subject,
                    "body": a.body,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in activities
            ],
        }

    return {
        **serialize_conversation(conversation, lead),
        "messages": [serialize_message(message) for message in messages],
        "consent": consent,
        "lead_360": lead_360,
    }


def consent_token(organization: Organization, channel: str, address: str) -> str:
    """Signed token for a public unsubscribe link (opt-out, no login required)."""
    import base64
    import hashlib

    payload = f"{organization.id}:{channel}:{address}"
    signature = hmac.new(
        settings.jwt_secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    encoded = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
    return f"{encoded}.{signature}"


def consent_from_token(session: Session, token: str) -> ChannelConsent:
    """Verify and apply an opt-out token. Raises ValueError on tampering."""
    import base64
    import hashlib

    try:
        encoded, signature = token.split(".", 1)
        payload = base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8")
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Invalid opt-out token.") from exc

    expected = hmac.new(
        settings.jwt_secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise ValueError("Invalid opt-out token.")

    organization_id, channel, address = payload.split(":", 2)
    organization = session.get(Organization, organization_id)
    if organization is None:
        raise ValueError("Invalid opt-out token.")
    return set_consent(
        session,
        organization,
        channel=channel,
        address=address,
        status="opted_out",
        source="public_opt_out_link",
    )


def inbox_metrics(session: Session, organization: Organization) -> dict:
    base = select(func.count(Conversation.id)).where(
        Conversation.organization_id == organization.id
    )
    open_count = session.scalar(base.where(Conversation.status == "open")) or 0
    pending_count = session.scalar(base.where(Conversation.status == "pending")) or 0
    resolved_count = session.scalar(base.where(Conversation.status == "resolved")) or 0
    unassigned = session.scalar(base.where(Conversation.assignee_id.is_(None))) or 0

    awaiting = session.scalar(
        base.where(Conversation.first_response_at.is_(None), Conversation.status != "resolved")
    ) or 0

    responded = session.scalars(
        select(Conversation).where(
            Conversation.organization_id == organization.id,
            Conversation.first_response_at.is_not(None),
        )
    ).all()
    durations = []
    for conversation in responded:
        created = conversation.created_at
        first = conversation.first_response_at
        if created and first and first >= created:
            durations.append((first - created).total_seconds() / 60)
    average = round(sum(durations) / len(durations), 1) if durations else None

    return {
        "open": int(open_count),
        "pending": int(pending_count),
        "resolved": int(resolved_count),
        "unassigned": int(unassigned),
        "awaiting_first_response": int(awaiting),
        "average_first_response_minutes": average,
    }


# ------------------------- server-side inbox views -------------------------

INBOX_VIEWS = (
    "all", "mine", "team", "unassigned", "unread", "waiting_customer",
    "waiting_agent", "snoozed", "resolved", "missed_calls",
    "callback_required", "followup_overdue", "high_priority", "sla_at_risk",
)


def _last_message_direction_subquery():
    return (
        select(ConversationMessage.direction)
        .where(ConversationMessage.conversation_id == Conversation.id)
        .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
        .limit(1)
        .scalar_subquery()
    )


def _inbox_base_conditions(
    organization: Organization,
    *,
    channel: str | None = None,
    assignee_id: str | None = None,
    unassigned: bool = False,
    priority: str | None = None,
    tag: str | None = None,
    team: str | None = None,
    query: str | None = None,
    date_from=None,
    date_to=None,
) -> list:
    conditions = [Conversation.organization_id == organization.id]
    if channel:
        conditions.append(Conversation.channel == channel)
    if assignee_id:
        conditions.append(Conversation.assignee_id == assignee_id)
    if unassigned:
        conditions.append(Conversation.assignee_id.is_(None))
    if priority:
        conditions.append(Conversation.priority == priority)
    if team:
        conditions.append(Conversation.team == team)
    if tag:
        conditions.append(cast(Conversation.tags, String).like(f'%"{tag}"%'))
    if query and query.strip():
        like = f"%{query.strip()}%"
        lead_ids = select(Lead.id).where(
            Lead.organization_id == organization.id,
            or_(
                Lead.company_name.ilike(like),
                Lead.email.ilike(like),
                Lead.phone.ilike(like),
            ),
        )
        conditions.append(or_(
            Conversation.subject.ilike(like),
            Conversation.team.ilike(like),
            Conversation.lead_id.in_(lead_ids),
        ))
    if date_from is not None:
        conditions.append(Conversation.last_message_at >= date_from)
    if date_to is not None:
        conditions.append(Conversation.last_message_at <= date_to)
    return conditions


def _inbox_view_condition(view: str, *, organization: Organization, me_id: str | None,
                         team: str | None, sla_hours: int, now_dt) -> list:
    from datetime import timedelta

    if view in (None, "all"):
        return []
    if view == "mine":
        if not me_id:
            return [Conversation.id.is_(None)]
        return [Conversation.assignee_id == me_id]
    if view == "team":
        return [Conversation.team.is_not(None)] if not team else []
    if view == "unassigned":
        return [Conversation.assignee_id.is_(None)]
    if view == "unread":
        return [Conversation.unread_count > 0]
    if view == "waiting_customer":
        return [
            Conversation.status != "resolved",
            _last_message_direction_subquery() == "outbound",
        ]
    if view == "waiting_agent":
        return [
            Conversation.status != "resolved",
            _last_message_direction_subquery() == "inbound",
        ]
    if view == "snoozed":
        return [Conversation.status == "snoozed"]
    if view == "resolved":
        return [Conversation.status == "resolved"]
    if view == "missed_calls":
        from app.telephony.models import CallRecord

        missed_lead_ids = select(CallRecord.lead_id).where(
            CallRecord.organization_id == organization.id,
            CallRecord.lead_id.is_not(None),
            CallRecord.status.in_(["no_answer", "busy", "failed"]),
        )
        return [Conversation.lead_id.in_(missed_lead_ids)]
    if view == "callback_required":
        return [cast(Conversation.tags, String).like('%"callback_required"%')]
    if view == "followup_overdue":
        from app.crm.models import CrmTask

        return [Conversation.lead_id.in_(select(CrmTask.lead_id).where(
            CrmTask.organization_id == organization.id,
            CrmTask.status == "open",
            CrmTask.due_at.is_not(None),
            CrmTask.due_at < now_dt,
        ))]
    if view == "high_priority":
        return [Conversation.priority.in_(["high", "urgent"])]
    if view == "sla_at_risk":
        return [
            Conversation.status.in_(["open", "pending"]),
            Conversation.updated_at < now_dt - timedelta(hours=sla_hours),
        ]
    return [Conversation.id.is_(None)]


def _serialize_rows(session: Session, rows: list[Conversation]) -> list[dict]:
    payload = []
    for conversation in rows:
        lead = session.get(Lead, conversation.lead_id) if conversation.lead_id else None
        last_message = session.scalar(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation.id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(1)
        )
        payload.append(serialize_conversation(conversation, lead, last_message))
    return payload


def list_conversations_page(
    session: Session,
    organization: Organization,
    *,
    view: str = "all",
    channel: str | None = None,
    status_filter: str | None = None,
    assignee_id: str | None = None,
    unassigned: bool = False,
    priority: str | None = None,
    tag: str | None = None,
    team: str | None = None,
    query: str | None = None,
    date_from=None,
    date_to=None,
    sla_hours: int = 4,
    me_id: str | None = None,
    sort: str = "last_message_at",
    order: str = "desc",
    page: int = 1,
    limit: int = 25,
) -> dict:
    """Server-side filtered, sorted and paginated inbox listing."""
    now_dt = now()
    page = max(1, int(page or 1))
    limit = max(1, min(int(limit or 25), 100))
    base = _inbox_base_conditions(
        organization, channel=channel, assignee_id=assignee_id,
        unassigned=unassigned, priority=priority, tag=tag, team=team,
        query=query, date_from=date_from, date_to=date_to,
    )
    if status_filter:
        base.append(Conversation.status == status_filter)
    view_conditions = _inbox_view_condition(
        view, organization=organization, me_id=me_id, team=team,
        sla_hours=sla_hours, now_dt=now_dt,
    )
    conditions = [*base, *view_conditions]
    total = int(session.scalar(
        select(func.count(Conversation.id)).where(and_(*conditions))
    ) or 0)

    sort_map = {
        "last_message_at": Conversation.last_message_at,
        "created_at": Conversation.created_at,
        "unread_count": Conversation.unread_count,
        "priority": case(
            (Conversation.priority == "urgent", 4),
            (Conversation.priority == "high", 3),
            (Conversation.priority == "normal", 2),
            (Conversation.priority == "low", 1),
            else_=0,
        ),
    }
    column = sort_map.get(sort or "last_message_at", Conversation.last_message_at)
    if str(order or "desc").lower() == "asc":
        ordering = (column.asc(), Conversation.id.asc())
    else:
        ordering = (column.desc(), Conversation.id.desc())
    rows = list(session.scalars(
        select(Conversation)
        .where(and_(*conditions))
        .order_by(*ordering)
        .offset((page - 1) * limit)
        .limit(limit)
    ).all())
    return {
        "items": _serialize_rows(session, rows),
        "total": total,
        "page": page,
        "limit": limit,
        "pages": (total + limit - 1) // limit if total else 0,
        "view": view,
    }


def inbox_filter_counts(
    session: Session,
    organization: Organization,
    *,
    channel: str | None = None,
    assignee_id: str | None = None,
    unassigned: bool = False,
    priority: str | None = None,
    tag: str | None = None,
    team: str | None = None,
    query: str | None = None,
    date_from=None,
    date_to=None,
    sla_hours: int = 4,
    me_id: str | None = None,
) -> dict:
    """Counts per inbox view calculated from authorized SQL records."""
    now_dt = now()
    base = _inbox_base_conditions(
        organization, channel=channel, assignee_id=assignee_id,
        unassigned=unassigned, priority=priority, tag=tag, team=team,
        query=query, date_from=date_from, date_to=date_to,
    )
    views: dict[str, int] = {}
    for view in INBOX_VIEWS:
        extra = _inbox_view_condition(
            view, organization=organization, me_id=me_id, team=team,
            sla_hours=sla_hours, now_dt=now_dt,
        )
        views[view] = int(session.scalar(
            select(func.count(Conversation.id)).where(and_(*base, *extra))
        ) or 0)
    channel_rows = session.execute(
        select(Conversation.channel, func.count(Conversation.id))
        .where(and_(*base))
        .group_by(Conversation.channel)
    ).all()
    return {
        "views": views,
        "total": views.get("all", 0),
        "channels": {str(ch): int(cnt) for ch, cnt in channel_rows},
    }


def bulk_update_conversations(
    session: Session,
    organization: Organization,
    conversation_ids: list[str],
    action: str,
    *,
    assignee_id: str | None = None,
    snoozed_until=None,
    priority: str | None = None,
    team: str | None = None,
    tag: str | None = None,
) -> dict:
    """Apply one authorized action to many tenant conversations."""
    wanted = list(dict.fromkeys(str(cid) for cid in conversation_ids if cid))[:500]
    if not wanted:
        raise ValueError("Select at least one conversation.")
    rows = list(session.scalars(select(Conversation).where(
        Conversation.organization_id == organization.id,
        Conversation.id.in_(wanted),
    )).all())
    timestamp = now()
    for conv in rows:
        if action == "assign":
            if not assignee_id:
                raise ValueError("assignee_id is required for assign.")
            conv.assignee_id = assignee_id
        elif action == "unassign":
            conv.assignee_id = None
        elif action == "mark_read":
            conv.unread_count = 0
        elif action == "mark_unread":
            conv.unread_count = max(1, conv.unread_count or 0)
        elif action == "resolve":
            conv.status = "resolved"
            conv.resolved_at = timestamp
            conv.snoozed_until = None
        elif action == "reopen":
            conv.status = "open"
            conv.resolved_at = None
            conv.snoozed_until = None
        elif action == "snooze":
            if snoozed_until is None:
                raise ValueError("snoozed_until is required for snooze.")
            conv.status = "snoozed"
            conv.snoozed_until = snoozed_until
        elif action == "priority":
            if priority not in ("low", "normal", "high", "urgent"):
                raise ValueError("A valid priority is required.")
            conv.priority = priority
        elif action == "team":
            conv.team = (team or None)
        elif action == "add_tag":
            clean = (tag or "").strip()
            if not clean:
                raise ValueError("tag is required for add_tag.")
            current = list(conv.tags or [])
            if clean not in current:
                conv.tags = [*current, clean][:50]
        elif action == "remove_tag":
            clean = (tag or "").strip()
            if not clean:
                raise ValueError("tag is required for remove_tag.")
            conv.tags = [t for t in (conv.tags or []) if t != clean]
        else:
            raise ValueError(f"Unknown bulk action '{action}'.")
    session.flush()
    updated_ids = [conv.id for conv in rows]
    session.commit()
    return {
        "updated": len(updated_ids),
        "ignored": len(wanted) - len(updated_ids),
        "ids": updated_ids,
    }

