"""Unified customer context service.

Projection layer over authoritative modules — never duplicates CRM data.
All queries are org-scoped; cross-tenant access is impossible by
construction (every lookup carries organization_id).
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.customer.models import (
    CommunicationIdentity,
    CustomerBriefing,
    CustomerFact,
    IdentityMergeAudit,
)
from app.telephony.numbers import normalize_e164

logger = logging.getLogger(__name__)

PHONE_CHANNELS = {"whatsapp", "sms", "voice"}
EMAIL_CHANNELS = {"email"}


def normalize_identity_address(channel: str, raw: str | None) -> str:
    """Canonical form for identity matching."""
    if not raw:
        return ""
    text = raw.strip()
    if channel in PHONE_CHANNELS:
        for region in (None, "US", "IN"):
            try:
                return normalize_e164(text, region)
            except ValueError:
                continue
        return ""  # unparseable → cannot deterministically match
    if channel in EMAIL_CHANNELS:
        return text.lower()
    return text  # provider ids (messenger PSID, instagram IGSID, web chat)


# ----------------------------------------------------------- identities --
def _match_crm(session: Session, org_id: str, channel: str,
               address: str):
    """Deterministic CRM match for a normalized address. Returns
    (lead_id, contact_id, ambiguous_candidates)."""
    from app.models import Contact, Lead

    candidates = []
    if channel in PHONE_CHANNELS and address:
        leads = session.scalars(select(Lead).where(
            Lead.organization_id == org_id, Lead.phone.isnot(None))).all()
        for lead in leads:
            try:
                if lead.phone and normalize_e164(lead.phone) == address:
                    candidates.append((lead.id, None))
            except ValueError:
                continue
        contacts = session.scalars(select(Contact).where(
            Contact.organization_id == org_id,
            Contact.phone.isnot(None), Contact.is_active == True)).all()  # noqa: E712
        for c in contacts:
            try:
                if c.phone and normalize_e164(c.phone) == address:
                    candidates.append((c.lead_id, c.id))
            except ValueError:
                continue
    elif channel in EMAIL_CHANNELS and address:
        lead = session.scalar(select(Lead).where(
            Lead.organization_id == org_id,
            func.lower(Lead.email) == address).limit(1))
        if lead:
            candidates.append((lead.id, None))
        contact = session.scalar(select(Contact).where(
            Contact.organization_id == org_id,
            func.lower(Contact.email) == address,
            Contact.is_active == True).limit(1))  # noqa: E712
        if contact:
            candidates.append((contact.lead_id, contact.id))

    # Dedupe identical (lead, contact) pairs.
    unique = list(dict.fromkeys(candidates))
    distinct_leads = {c[0] for c in unique}
    if len(distinct_leads) > 1:
        return None, None, unique  # ambiguous → review workflow
    if unique:
        return unique[0][0], unique[0][1], unique
    return None, None, []


def resolve_identity(session: Session, org_id: str, channel: str,
                     address: str, *, source: str = "inbound",
                     display_name: str | None = None) -> CommunicationIdentity:
    """Get-or-create the identity for a channel address and deterministically
    link it to CRM when exactly one match exists. Ambiguous matches stay
    ``unresolved`` for the review workflow — never auto-merged."""
    norm = normalize_identity_address(channel, address)
    if not norm:
        raise ValueError("Cannot normalize identity address.")

    identity = session.scalar(select(CommunicationIdentity).where(
        CommunicationIdentity.organization_id == org_id,
        CommunicationIdentity.channel == channel,
        CommunicationIdentity.address == norm))
    if identity is None:
        identity = CommunicationIdentity(
            organization_id=org_id, channel=channel, address=norm,
            status="unresolved", provenance={"source": source})
        session.add(identity)
        session.flush()

    identity.last_seen_at = datetime.now(timezone.utc)
    if display_name and not identity.display_name:
        identity.display_name = display_name[:300]

    if identity.status in ("unresolved", "ambiguous") and not identity.lead_id:
        lead_id, contact_id, candidates = _match_crm(
            session, org_id, channel, norm)
        if candidates and len({c[0] for c in candidates}) == 1:
            identity.lead_id = lead_id
            identity.contact_id = contact_id
            identity.status = "linked"
            identity.provenance = {
                **(identity.provenance or {}),
                "match": "deterministic_address",
                "matched_at": datetime.now(timezone.utc).isoformat(),
            }
        elif len({c[0] for c in candidates}) > 1:
            identity.status = "ambiguous"
            identity.provenance = {
                **(identity.provenance or {}),
                "candidates": candidates[:10],
            }
    return identity


def _audit(session: Session, org_id: str, identity_id: str, action: str,
           actor: str | None, detail: dict) -> None:
    session.add(IdentityMergeAudit(
        organization_id=org_id, identity_id=identity_id, action=action,
        actor_user_id=actor, detail=detail))


def link_identity(session: Session, org_id: str, identity_id: str,
                  lead_id: str, contact_id: str | None = None,
                  actor: str | None = None) -> CommunicationIdentity:
    """Manual agent link — always audited."""
    from app.models import Lead
    identity = session.scalar(select(CommunicationIdentity).where(
        CommunicationIdentity.id == identity_id,
        CommunicationIdentity.organization_id == org_id))
    if not identity:
        raise LookupError("Identity not found.")
    lead = session.scalar(select(Lead.id).where(
        Lead.id == lead_id, Lead.organization_id == org_id))
    if not lead:
        raise LookupError("Lead not found in this organization.")
    prev = {"lead_id": identity.lead_id, "contact_id": identity.contact_id,
            "status": identity.status}
    identity.lead_id = lead_id
    identity.contact_id = contact_id
    identity.status = "linked"
    identity.provenance = {
        **(identity.provenance or {}),
        "manual_link": {"by": actor,
                        "at": datetime.now(timezone.utc).isoformat()},
    }
    _audit(session, org_id, identity.id, "linked", actor,
           {"previous": prev, "lead_id": lead_id, "contact_id": contact_id})
    session.commit()
    return identity


def unlink_identity(session: Session, org_id: str, identity_id: str,
                    actor: str | None = None) -> CommunicationIdentity:
    identity = session.scalar(select(CommunicationIdentity).where(
        CommunicationIdentity.id == identity_id,
        CommunicationIdentity.organization_id == org_id))
    if not identity:
        raise LookupError("Identity not found.")
    prev = {"lead_id": identity.lead_id, "contact_id": identity.contact_id}
    identity.lead_id = None
    identity.contact_id = None
    identity.status = "unresolved"
    _audit(session, org_id, identity.id, "unlinked", actor,
           {"previous": prev})
    session.commit()
    return identity


# ------------------------------------------------------------- timeline --
def customer_timeline(session: Session, org_id: str, *,
                      lead_id: str | None = None,
                      contact_id: str | None = None,
                      limit: int = 100,
                      before: datetime | None = None) -> list[dict]:
    """Unified chronological feed across channels for one customer.

    Sources (all org-scoped, referenced not duplicated):
      - conversation_messages (email/whatsapp/sms/messenger/instagram/web)
      - telephony_calls (inbound/outbound/missed)
      - crm_activities (notes, meetings, tasks, system)
      - crm_tasks (open follow-ups surface via context, not timeline)
    """
    from app.models import Contact, Lead
    from app.crm.models import Activity, Opportunity
    from app.conversations.models import (
        Conversation, ConversationMessage)
    from app.telephony.models import CallRecord

    items: list[dict] = []

    conv_ids = select(Conversation.id).where(
        Conversation.organization_id == org_id)
    if lead_id:
        conv_ids = conv_ids.where(Conversation.lead_id == lead_id)
    if contact_id:
        conv_ids = conv_ids.where(Conversation.contact_id == contact_id)
    conv_ids = conv_ids.scalar_subquery()

    msg_q = select(ConversationMessage).where(
        ConversationMessage.organization_id == org_id,
        ConversationMessage.conversation_id.in_(conv_ids))
    if before:
        msg_q = msg_q.where(ConversationMessage.created_at < before)
    for m in session.scalars(msg_q.order_by(
            ConversationMessage.created_at.desc()).limit(limit)).all():
        items.append({
            "type": "message", "id": m.id, "channel": m.channel,
            "direction": m.direction, "occurred_at": m.created_at,
            "title": (m.subject or m.body or "")[:140],
            "body": m.body if m.direction == "note" else None,
            "status": m.status, "author_user_id": m.author_user_id,
            "conversation_id": m.conversation_id,
            "source": "conversation_message",
        })

    call_q = select(CallRecord).where(CallRecord.organization_id == org_id)
    if lead_id:
        call_q = call_q.where(CallRecord.lead_id == lead_id)
    if contact_id:
        contact_lead = session.scalar(select(Contact.lead_id).where(
            Contact.id == contact_id,
            Contact.organization_id == org_id))
        call_q = call_q.where(CallRecord.lead_id == contact_lead)
    if before:
        call_q = call_q.where(CallRecord.created_at < before)
    for c in session.scalars(call_q.order_by(
            CallRecord.created_at.desc()).limit(limit)).all():
        items.append({
            "type": "call", "id": c.id, "channel": "voice",
            "direction": c.direction, "occurred_at": c.created_at,
            "title": f"{c.direction} call {c.from_number} → {c.to_number}",
            "status": c.status, "duration_seconds": c.duration_seconds,
            "disposition_code": c.disposition_code,
            "has_recording": bool(c.recording_url),
            "has_transcript": bool(c.transcript),
            "simulated": c.simulated,
            "source": "call_record",
        })

    act_q = select(Activity).where(Activity.organization_id == org_id)
    conds = []
    if lead_id:
        conds.append(Activity.lead_id == lead_id)
    if contact_id:
        conds.append(Activity.contact_id == contact_id)
    if conds:
        act_q = act_q.where(or_(*conds))
    else:
        act_q = act_q.where(Activity.lead_id.is_(None),
                            Activity.contact_id.is_(None))
    if before:
        act_q = act_q.where(Activity.occurred_at < before)
    for a in session.scalars(act_q.order_by(
            Activity.occurred_at.desc()).limit(limit)).all():
        meta = a.activity_metadata or {}
        items.append({
            "type": "activity", "id": a.id,
            "channel": "internal" if a.activity_type == "note" else "system",
            "direction": "note" if a.activity_type == "note" else "system",
            "occurred_at": a.occurred_at,
            "title": a.subject, "body": a.body,
            "activity_type": a.activity_type,
            "note_category": meta.get("category"),
            "pinned": bool(meta.get("pinned")),
            "visibility": meta.get("visibility", "organization"),
            "internal": a.activity_type == "note",
            "source": "crm_activity",
        })

    items.sort(key=lambda i: i["occurred_at"] or datetime.min.replace(
        tzinfo=timezone.utc), reverse=True)
    return items[:limit]


# ------------------------------------------------------------- context ---
def customer_context(session: Session, org_id: str, lead_id: str) -> dict:
    """Right-panel payload: everything an agent needs without leaving the
    conversation. Deterministic — no LLM call on the hot path."""
    from app.models import Contact, Lead
    from app.crm.models import Activity, CrmTask, Opportunity
    from app.conversations.models import (
        Conversation, ConversationMessage)
    from app.telephony.models import CallRecord

    lead = session.scalar(select(Lead).where(
        Lead.id == lead_id, Lead.organization_id == org_id))
    if not lead:
        raise LookupError("Lead not found.")

    contacts = session.scalars(select(Contact).where(
        Contact.lead_id == lead.id,
        Contact.organization_id == org_id,
        Contact.is_active == True).limit(20)).all()  # noqa: E712

    identities = session.scalars(select(CommunicationIdentity).where(
        CommunicationIdentity.organization_id == org_id,
        or_(CommunicationIdentity.lead_id == lead.id,
            CommunicationIdentity.contact_id.in_(
                [c.id for c in contacts] or ["-"]))).limit(50)).all()

    convos = session.scalars(select(Conversation).where(
        Conversation.organization_id == org_id,
        or_(Conversation.lead_id == lead.id,
            Conversation.contact_id.in_([c.id for c in contacts] or ["-"]))
    ).order_by(Conversation.last_message_at.desc()).limit(10)).all()

    calls = session.scalars(select(CallRecord).where(
        CallRecord.organization_id == org_id,
        CallRecord.lead_id == lead.id
    ).order_by(CallRecord.created_at.desc()).limit(10)).all()

    opps = session.scalars(select(Opportunity).where(
        Opportunity.organization_id == org_id,
        Opportunity.lead_id == lead.id,
        Opportunity.status != "lost").limit(10)).all()

    tasks = session.scalars(select(CrmTask).where(
        CrmTask.organization_id == org_id,
        CrmTask.status == "open",
        or_(CrmTask.lead_id == lead.id,
            CrmTask.contact_id.in_([c.id for c in contacts] or ["-"]))
    ).order_by(CrmTask.due_at.asc().nullslast()).limit(10)).all()

    note_rows = session.scalars(select(Activity).where(
        Activity.organization_id == org_id,
        Activity.lead_id == lead.id,
        Activity.activity_type == "note",
    ).order_by(Activity.occurred_at.desc()).limit(20)).all()
    pinned_notes = [n for n in note_rows
                    if (n.activity_metadata or {}).get("pinned")][:5]

    last_inbound = session.scalar(select(func.max(ConversationMessage.created_at))
        .select_from(ConversationMessage)
        .join(Conversation, ConversationMessage.conversation_id == Conversation.id)
        .where(Conversation.organization_id == org_id,
               Conversation.lead_id == lead.id,
               ConversationMessage.direction == "inbound"))

    briefing = session.scalar(select(CustomerBriefing).where(
        CustomerBriefing.organization_id == org_id,
        CustomerBriefing.lead_id == lead.id,
        CustomerBriefing.status == "ready"
    ).order_by(CustomerBriefing.version.desc()).limit(1))

    return {
        "lead": {
            "id": lead.id, "company_name": lead.company_name,
            "email": lead.email, "phone": lead.phone,
            "lifecycle_stage": lead.lifecycle_stage,
            "qualification_status": lead.qualification_status,
            "score": lead.score, "industry": lead.industry,
            "location": lead.location, "domain": lead.domain,
        },
        "contacts": [{
            "id": c.id, "name": c.name, "title": c.title,
            "email": c.email, "phone": c.phone,
            "is_key_decision_maker": c.is_key_decision_maker,
        } for c in contacts],
        "identities": [{
            "id": i.id, "channel": i.channel, "address": i.address,
            "status": i.status, "verified": i.verified,
            "display_name": i.display_name,
        } for i in identities],
        "conversations": [{
            "id": c.id, "channel": c.channel, "status": c.status,
            "priority": c.priority, "unread_count": c.unread_count,
            "assignee_id": c.assignee_id, "last_message_at": c.last_message_at,
            "subject": c.subject,
        } for c in convos],
        "recent_calls": [{
            "id": c.id, "direction": c.direction, "status": c.status,
            "from_number": c.from_number, "to_number": c.to_number,
            "duration_seconds": c.duration_seconds,
            "disposition_code": c.disposition_code,
            "created_at": c.created_at, "simulated": c.simulated,
        } for c in calls],
        "opportunities": [{
            "id": o.id, "name": o.name, "amount_cents": o.amount_cents,
            "currency": o.currency, "status": o.status,
        } for o in opps],
        "open_tasks": [{
            "id": t.id, "title": t.title, "due_at": t.due_at,
            "priority": t.priority, "status": t.status,
        } for t in tasks],
        "pinned_notes": [{
            "id": a.id, "subject": a.subject, "body": a.body,
            "occurred_at": a.occurred_at,
            "category": (a.activity_metadata or {}).get("category"),
        } for a in pinned_notes],
        "last_inbound_at": last_inbound,
        "briefing": ({
            "version": briefing.version,
            "content": briefing.content,
            "generated_by": briefing.generated_by,
            "generated_at": briefing.generated_at,
        } if briefing else None),
    }


# ---------------------------------------------------------------- facts --
def add_fact(session: Session, org_id: str, *, lead_id: str,
             fact_type: str, fact_text: str,
             source_type: str | None = None, source_id: str | None = None,
             evidence: str | None = None, confidence: float | None = None,
             status: str = "ai_inferred",
             actor: str | None = None) -> CustomerFact:
    """Add a fact. ``human_confirmed`` requires an actor; inferred facts
    never overwrite confirmed ones — contradictions supersede instead."""
    from app.models import Lead
    lead = session.scalar(select(Lead.id).where(
        Lead.id == lead_id, Lead.organization_id == org_id))
    if not lead:
        raise LookupError("Lead not found.")

    if status == "human_confirmed" and not actor:
        raise ValueError("human_confirmed facts require an actor.")

    # Contradiction handling: same type + same lead, different text →
    # supersede prior *inferred* facts of the same type (never touch
    # human_confirmed rows).
    prior = session.scalars(select(CustomerFact).where(
        CustomerFact.organization_id == org_id,
        CustomerFact.lead_id == lead_id,
        CustomerFact.fact_type == fact_type,
        CustomerFact.status.in_(["ai_inferred", "human_confirmed"]),
    )).all()
    new_fact = CustomerFact(
        organization_id=org_id, lead_id=lead_id, fact_type=fact_type,
        fact_text=fact_text.strip(), source_type=source_type,
        source_id=source_id, evidence=evidence, confidence=confidence,
        status=status, confirmed_by=actor if status == "human_confirmed" else None,
        confirmed_at=datetime.now(timezone.utc) if status == "human_confirmed" else None,
    )
    session.add(new_fact)
    session.flush()
    for old in prior:
        if old.fact_text.strip().lower() != new_fact.fact_text.strip().lower():
            if old.status == "ai_inferred":
                old.status = "superseded"
                old.superseded_by = new_fact.id
            # human_confirmed contradictions stay — flagged via status
            # "disputed" only when explicitly disputed by an agent.
    session.commit()
    session.refresh(new_fact)
    return new_fact


def confirm_fact(session: Session, org_id: str, fact_id: str,
                 actor: str) -> CustomerFact:
    fact = session.scalar(select(CustomerFact).where(
        CustomerFact.id == fact_id,
        CustomerFact.organization_id == org_id))
    if not fact:
        raise LookupError("Fact not found.")
    fact.status = "human_confirmed"
    fact.confirmed_by = actor
    fact.confirmed_at = datetime.now(timezone.utc)
    session.commit()
    return fact


def dispute_fact(session: Session, org_id: str, fact_id: str,
                 actor: str) -> CustomerFact:
    fact = session.scalar(select(CustomerFact).where(
        CustomerFact.id == fact_id,
        CustomerFact.organization_id == org_id))
    if not fact:
        raise LookupError("Fact not found.")
    fact.status = "disputed"
    session.commit()
    return fact


# ------------------------------------------------------------- briefing --
def _source_hash(session: Session, org_id: str, lead_id: str) -> str:
    """Cheap freshness fingerprint: latest activity/message/call timestamps."""
    from app.conversations.models import Conversation, ConversationMessage
    from app.telephony.models import CallRecord
    latest = None
    for ts in (
        session.scalar(select(func.max(ConversationMessage.created_at))
            .join(Conversation, ConversationMessage.conversation_id == Conversation.id)
            .where(Conversation.organization_id == org_id,
                   Conversation.lead_id == lead_id)),
        session.scalar(select(func.max(CallRecord.created_at)).where(
            CallRecord.organization_id == org_id, CallRecord.lead_id == lead_id)),
        session.scalar(select(func.max(CustomerFact.created_at)).where(
            CustomerFact.organization_id == org_id,
            CustomerFact.lead_id == lead_id)),
    ):
        if ts and (latest is None or ts > latest):
            latest = ts
    return hashlib.sha256(str(latest).encode()).hexdigest()[:16] if latest else "empty"


def generate_briefing(session: Session, org_id: str, lead_id: str,
                      *, use_ai: bool = True) -> CustomerBriefing:
    """Versioned briefing. Deterministic base always succeeds; AI enrichment
    is attempted once and failures degrade gracefully (status stays ready
    with generated_by='deterministic')."""
    from app.models import Lead

    lead = session.scalar(select(Lead).where(
        Lead.id == lead_id, Lead.organization_id == org_id))
    if not lead:
        raise LookupError("Lead not found.")

    ctx = customer_context(session, org_id, lead_id)
    facts = session.scalars(select(CustomerFact).where(
        CustomerFact.organization_id == org_id,
        CustomerFact.lead_id == lead_id,
        CustomerFact.status.in_(["ai_inferred", "human_confirmed"])
    ).order_by(CustomerFact.created_at.desc()).limit(30)).all()

    base = {
        "who": f"{lead.company_name} ({lead.industry or 'industry unknown'})",
        "stage": lead.lifecycle_stage,
        "qualification": lead.qualification_status,
        "score": lead.score,
        "open_opportunities": len(ctx["opportunities"]),
        "open_tasks": len(ctx["open_tasks"]),
        "unread_conversations": sum(c["unread_count"] for c in ctx["conversations"]),
        "last_inbound_at": ctx["last_inbound_at"].isoformat()
            if ctx["last_inbound_at"] else None,
        "key_facts": [{
            "type": f.fact_type, "text": f.fact_text,
            "status": f.status, "confidence": f.confidence,
        } for f in facts[:15]],
        "pinned_notes": [n["subject"] for n in ctx["pinned_notes"][:5]],
        "recent_calls": [{
            "direction": c["direction"], "status": c["status"],
            "disposition": c["disposition_code"],
            "at": c["created_at"].isoformat() if c["created_at"] else None,
        } for c in ctx["recent_calls"][:5]],
    }

    content = dict(base)
    generated_by = "deterministic"
    src_hash = _source_hash(session, org_id, lead_id)

    if use_ai:
        try:
            from app.ai.service import converse_json
            ai_out = converse_json(
                "You are a sales-intelligence briefing engine. Given the "
                "customer data, produce a concise JSON briefing with keys: "
                "summary (2-3 sentences), why_contacting, requirements, "
                "objections, interests, promises_made, promises_received, "
                "open_questions, suggested_next_action. Ground every claim "
                "in the provided data; use empty arrays when unknown.",
                {"customer": base},
                session=session, org_id=org_id, max_tokens=1200)
            if isinstance(ai_out, dict):
                content["ai"] = ai_out
                generated_by = "ai"
        except Exception as exc:
            logger.info("AI briefing unavailable for lead %s: %s", lead_id, exc)
            content["ai_error"] = "unavailable"

    prev = session.scalar(select(func.max(CustomerBriefing.version)).where(
        CustomerBriefing.organization_id == org_id,
        CustomerBriefing.lead_id == lead_id)) or 0
    briefing = CustomerBriefing(
        organization_id=org_id, lead_id=lead_id, version=prev + 1,
        content=content, source_hash=src_hash, generated_by=generated_by,
        status="ready")
    session.add(briefing)
    session.commit()
    session.refresh(briefing)
    return briefing


def latest_briefing(session: Session, org_id: str, lead_id: str):
    return session.scalar(select(CustomerBriefing).where(
        CustomerBriefing.organization_id == org_id,
        CustomerBriefing.lead_id == lead_id,
        CustomerBriefing.status == "ready"
    ).order_by(CustomerBriefing.version.desc()).limit(1))


# -------------------------------------------------------------- signals --
def attention_signals(session: Session, org_id: str, lead_id: str) -> list[dict]:
    """Deterministic 'needs attention' indicators — no speculation."""
    from app.conversations.models import Conversation, ConversationMessage
    from app.crm.models import CrmTask, Opportunity
    from app.telephony.models import CallRecord

    signals: list[dict] = []
    now = datetime.now(timezone.utc)

    # Missed/unreturned inbound call in last 48h
    missed = session.scalars(select(CallRecord).where(
        CallRecord.organization_id == org_id,
        CallRecord.lead_id == lead_id,
        CallRecord.direction == "inbound",
        CallRecord.status.in_(["no_answer", "busy", "failed"]),
        CallRecord.created_at >= now - timedelta(hours=48),
    )).all()
    if missed:
        signals.append({
            "kind": "missed_call", "severity": "high",
            "message": f"{len(missed)} missed inbound call(s) in 48h",
            "evidence_id": missed[0].id,
        })

    # Customer awaiting reply > 24h
    last_in = session.scalar(select(func.max(ConversationMessage.created_at))
        .join(Conversation, ConversationMessage.conversation_id == Conversation.id)
        .where(Conversation.organization_id == org_id,
               Conversation.lead_id == lead_id,
               ConversationMessage.direction == "inbound"))
    last_out = session.scalar(select(func.max(ConversationMessage.created_at))
        .join(Conversation, ConversationMessage.conversation_id == Conversation.id)
        .where(Conversation.organization_id == org_id,
               Conversation.lead_id == lead_id,
               ConversationMessage.direction == "outbound"))
    if last_in and (not last_out or last_in > last_out):
        age_h = (now - last_in).total_seconds() / 3600
        if age_h > 24:
            signals.append({
                "kind": "awaiting_reply", "severity": "medium",
                "message": f"Customer waiting {int(age_h)}h for a reply",
                "evidence_id": None,
            })

    # Overdue tasks
    overdue = session.scalars(select(CrmTask).where(
        CrmTask.organization_id == org_id,
        CrmTask.lead_id == lead_id,
        CrmTask.status == "open",
        CrmTask.due_at < now,
    )).all()
    if overdue:
        signals.append({
            "kind": "overdue_task", "severity": "medium",
            "message": f"{len(overdue)} overdue follow-up task(s)",
            "evidence_id": overdue[0].id,
        })

    # Stale open opportunity (>14d no activity)
    stale_opps = session.scalars(select(Opportunity).where(
        Opportunity.organization_id == org_id,
        Opportunity.lead_id == lead_id,
        Opportunity.status.in_(["open", "active", "proposal"]),
    )).all()
    for opp in stale_opps:
        updated = getattr(opp, "updated_at", None) or getattr(opp, "created_at", None)
        if updated and (now - updated).days > 14:
            signals.append({
                "kind": "stale_opportunity", "severity": "low",
                "message": f"Opportunity '{opp.name}' inactive { (now - updated).days }d",
                "evidence_id": opp.id,
            })

    # Unresolved conversations with unread inbound
    unread = session.scalar(select(func.coalesce(func.sum(
        Conversation.unread_count), 0)).where(
        Conversation.organization_id == org_id,
        Conversation.lead_id == lead_id,
        Conversation.status == "open"))
    if unread and unread > 0:
        signals.append({
            "kind": "unread_messages", "severity": "medium",
            "message": f"{unread} unread message(s) across open conversations",
            "evidence_id": None,
        })

    return signals

