"""Customer identity merge: duplicate detection, preview, transactional
merge and safe restoration.

Operates on authoritative CRM/communication tables — moves records between
``leads`` rows, never duplicates them. Every merge writes an immutable
``identity_merge_audit`` row containing pre-merge snapshots sufficient to
restore; restore only reverts records that have not been touched since.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.customer.models import (
    CommunicationIdentity,
    CustomerFact,
    IdentityMergeAudit,
)
from app.customer.service import EMAIL_CHANNELS, PHONE_CHANNELS, _audit
from app.telephony.numbers import normalize_e164

logger = logging.getLogger(__name__)

_LEAD_FIELDS = ("company_name", "company_key", "domain", "industry",
                "designation", "location", "email", "revenue", "phone",
                "remarks", "key_person_info", "owner_id", "lifecycle_stage",
                "qualification_status", "score", "source", "merged_into_id")

def _entries():
    from app.conversations.models import Conversation
    from app.crm.models import Activity, CrmTask, Opportunity
    from app.telephony.models import CallRecord
    return {
        "identities": CommunicationIdentity,
        "conversations": Conversation,
        "calls": CallRecord,
        "facts": CustomerFact,
        "activities": Activity,
        "opportunities": Opportunity,
        "tasks": CrmTask,
    }


def _lead_snapshot(lead) -> dict:
    return {f: getattr(lead, f, None) for f in _LEAD_FIELDS}


def _lead_brief(lead) -> dict:
    return {"id": lead.id, "company_name": lead.company_name,
            "domain": lead.domain, "email": lead.email, "phone": lead.phone,
            "lifecycle_stage": lead.lifecycle_stage,
            "merged_into_id": lead.merged_into_id}


def _norm_email(v):
    return (v or "").strip().lower() or None


def _norm_phone(v):
    try:
        return normalize_e164(v, None) if v else None
    except ValueError:
        return None


def duplicate_candidates(session: Session, org_id: str,
                         lead_id: str) -> list[dict]:
    """Deterministic + heuristic duplicate candidates for a lead.

    Deterministic: shared normalized email/phone across lead fields,
    contact fields or linked communication identities. Heuristic: same
    company_key — surfaced with reasons, never auto-merged. Dismissed
    pairs are suppressed unless deterministic evidence exists.
    """
    from app.models import Contact, Lead

    lead = session.scalar(select(Lead).where(
        Lead.id == lead_id, Lead.organization_id == org_id))
    if not lead:
        raise LookupError("Lead not found.")

    emails = {_norm_email(lead.email)} - {None}
    phones = {_norm_phone(lead.phone)} - {None}
    for c in session.scalars(select(Contact).where(
            Contact.lead_id == lead.id,
            Contact.organization_id == org_id,
            Contact.is_active.is_(True))).all():
        e, p = _norm_email(c.email), _norm_phone(c.phone)
        if e:
            emails.add(e)
        if p:
            phones.add(p)
    for ident in session.scalars(select(CommunicationIdentity).where(
            CommunicationIdentity.organization_id == org_id,
            CommunicationIdentity.lead_id == lead.id)).all():
        if ident.channel in EMAIL_CHANNELS and ident.address:
            emails.add(ident.address.strip().lower())
        elif ident.channel in PHONE_CHANNELS:
            n = _norm_phone(ident.address)
            if n:
                phones.add(n)

    scored: dict[str, dict] = {}

    def _add(other, reason: str, deterministic: bool):
        if not other or other.id == lead.id or other.merged_into_id:
            return
        entry = scored.setdefault(other.id, {
            "lead": _lead_brief(other), "reasons": [],
            "deterministic": False})
        if reason not in entry["reasons"]:
            entry["reasons"].append(reason)
        entry["deterministic"] = entry["deterministic"] or deterministic

    other_leads = session.scalars(select(Lead).where(
        Lead.organization_id == org_id,
        Lead.id != lead.id,
        Lead.merged_into_id.is_(None))).all()
    other_ids = [l.id for l in other_leads]
    lead_by_id = {l.id: l for l in other_leads}

    if emails:
        for l in other_leads:
            if _norm_email(l.email) in emails:
                _add(l, "same email address", True)
    if phones:
        for l in other_leads:
            if _norm_phone(l.phone) in phones:
                _add(l, "same phone number", True)
    for c in session.scalars(select(Contact).where(
            Contact.organization_id == org_id,
            Contact.lead_id.in_(other_ids),
            Contact.is_active.is_(True))).all():
        e, p = _norm_email(c.email), _norm_phone(c.phone)
        if (e and e in emails) or (p and p in phones):
            _add(lead_by_id.get(c.lead_id),
                 "shared contact email/phone", True)
    for ident in session.scalars(select(CommunicationIdentity).where(
            CommunicationIdentity.organization_id == org_id,
            CommunicationIdentity.lead_id.in_(other_ids))).all():
        if ident.channel in EMAIL_CHANNELS:
            addr = ident.address.strip().lower()
            hit = addr in emails
        elif ident.channel in PHONE_CHANNELS:
            addr = _norm_phone(ident.address)
            hit = bool(addr) and addr in phones
        else:
            hit = False
        if hit:
            _add(lead_by_id.get(ident.lead_id),
                 f"shared {ident.channel} identity", True)
    if lead.company_key:
        for l in other_leads:
            if l.company_key and \
                    l.company_key.lower() == lead.company_key.lower():
                _add(l, "same company name", False)

    dismissed = set()
    for a in session.scalars(select(IdentityMergeAudit).where(
            IdentityMergeAudit.organization_id == org_id,
            IdentityMergeAudit.action == "duplicate_dismissed")).all():
        pair = (a.detail or {}).get("pair") or []
        if lead_id in pair:
            dismissed.add(tuple(sorted(pair)))

    out = []
    for cid, entry in scored.items():
        pair = tuple(sorted([lead_id, cid]))
        if pair in dismissed and not entry["deterministic"]:
            continue
        out.append({**entry["lead"], "reasons": entry["reasons"],
                    "deterministic": entry["deterministic"]})
    out.sort(key=lambda x: (not x["deterministic"], x["company_name"] or ""))
    return out


def merge_preview(session: Session, org_id: str, survivor_id: str,
                  source_ids: list[str]) -> dict:
    """What a merge would move — returned before the user commits."""
    from app.models import Contact, Lead

    survivor = session.scalar(select(Lead).where(
        Lead.id == survivor_id, Lead.organization_id == org_id))
    if not survivor or survivor.merged_into_id:
        raise LookupError("Surviving lead not found.")

    models = _entries()
    org_scoped = {"identities", "conversations", "calls", "facts"}
    sources, totals, conflicts = [], {}, []
    for sid in dict.fromkeys(source_ids):
        if sid == survivor_id:
            continue
        src = session.scalar(select(Lead).where(
            Lead.id == sid, Lead.organization_id == org_id))
        if not src:
            conflicts.append({"source_id": sid, "issue": "not found"})
            continue
        if src.merged_into_id:
            conflicts.append({"source_id": sid, "issue": "already merged"})
            continue
        counts = {}
        for label, model in models.items():
            if label == "contacts":
                continue
            q = select(func.count()).select_from(model).where(
                model.lead_id == sid)
            if label in org_scoped:
                q = q.where(model.organization_id == org_id)
            counts[label] = session.scalar(q) or 0
        counts["contacts"] = session.scalar(select(func.count()).select_from(
            Contact).where(Contact.lead_id == sid)) or 0
        field_diffs = {
            f: {"survivor": getattr(survivor, f, None),
                "source": getattr(src, f, None)}
            for f in ("email", "phone", "domain", "industry", "location",
                      "revenue", "owner_id", "lifecycle_stage",
                      "qualification_status")
            if getattr(src, f, None)
            and getattr(survivor, f, None) != getattr(src, f, None)}
        sources.append({"lead": _lead_brief(src), "counts": counts,
                        "field_differences": field_diffs})
        for k, v in counts.items():
            totals[k] = totals.get(k, 0) + v
    return {"survivor": {**_lead_snapshot(survivor), "id": survivor.id},
            "sources": sources, "conflicts": conflicts, "totals": totals}


def merge_customer_records(session: Session, org_id: str, survivor_id: str,
                           source_ids: list[str], actor: str | None = None,
                           field_overrides: dict | None = None) -> dict:
    """Transactional merge of duplicate customer records.

    Moves identities, conversations, calls, facts, contacts, activities,
    opportunities and tasks onto the survivor; fills empty survivor fields
    from donors; marks sources ``merged_into_id``. Writes an immutable
    audit row with pre-merge snapshots for safe restoration.
    """
    from app.models import Contact, Lead

    preview = merge_preview(session, org_id, survivor_id, source_ids)
    if preview["conflicts"]:
        raise ValueError(f"Merge conflicts: {preview['conflicts']}")
    survivor = session.get(Lead, survivor_id)
    models = _entries()
    org_scoped = {"identities", "conversations", "calls", "facts"}

    merged_at = datetime.now(timezone.utc)
    donors = [d for d in (session.get(Lead, sid) for sid in source_ids
                          if sid and sid != survivor_id)
              if d and not d.merged_into_id]

    # Field resolution: explicit overrides win, then donor fill for blanks.
    planned = {k: v for k, v in (field_overrides or {}).items()
               if k in _LEAD_FIELDS}
    for f in ("domain", "email", "industry", "location", "revenue", "phone",
              "key_person_info", "designation", "remarks"):
        if f not in planned and not getattr(survivor, f, None):
            for d in donors:
                if getattr(d, f, None):
                    planned[f] = getattr(d, f)
                    break
    field_changes = {f: {"before": getattr(survivor, f, None), "after": v}
                     for f, v in planned.items()
                     if getattr(survivor, f, None) != v}
    for f, v in planned.items():
        setattr(survivor, f, v)

    audit_sources, moved_totals = [], {}
    for src in donors:
        src_id = src.id
        moved: dict = {}
        contact_actions = []
        for c in session.scalars(select(Contact).where(
                Contact.lead_id == src_id)).all():
            conds = []
            if c.email:
                conds.append(Contact.email == c.email)
            if c.apollo_id:
                conds.append(Contact.apollo_id == c.apollo_id)
            clash = session.scalar(select(Contact).where(
                Contact.lead_id == survivor_id,
                Contact.is_active.is_(True), or_(*conds),
                Contact.id != c.id).limit(1)) if conds else None
            if clash:
                c.is_active = False
                contact_actions.append({"id": c.id, "action": "deactivated"})
            else:
                c.lead_id = survivor_id
                contact_actions.append({"id": c.id, "action": "moved",
                                        "prev_lead_id": src_id})
        moved["contacts"] = contact_actions

        for label, model in models.items():
            q = select(model.id).where(model.lead_id == src_id)
            if label in org_scoped:
                q = q.where(model.organization_id == org_id)
            ids = [r[0] if isinstance(r, tuple) else r
                   for r in session.scalars(q).all()]
            if ids:
                session.execute(update(model).where(model.id.in_(ids))
                                .values(lead_id=survivor_id))
            moved[label] = ids
            moved_totals[label] = moved_totals.get(label, 0) + len(ids)

        audit_sources.append({
            "source_id": src_id,
            "lead_snapshot": _lead_snapshot(src),
            "moved": moved,
        })
        src.merged_into_id = survivor_id
        src.lifecycle_stage = "merged"

    audit = IdentityMergeAudit(
        organization_id=org_id, identity_id=survivor_id,
        action="merged", actor_user_id=actor,
        detail={"survivor": {"id": survivor_id,
                             "fields_before": field_changes},
                "sources": audit_sources,
                "merged_at": merged_at.isoformat(),
                "totals": moved_totals})
    session.add(audit)
    session.flush()
    from app.crm.models import Activity
    session.add(Activity(
        organization_id=org_id, lead_id=survivor_id,
        activity_type="system", subject="Customer records merged",
        body=f"Merged {len(donors)} duplicate record(s).",
        activity_metadata={"audit_id": audit.id, "totals": moved_totals}))
    _audit(session, org_id, survivor_id, "merged", actor,
           {"audit_id": audit.id,
            "sources": [s["source_id"] for s in audit_sources]})
    session.commit()
    session.refresh(audit)
    return {"audit_id": audit.id, "survivor_id": survivor_id,
            "merged_sources": [s["source_id"] for s in audit_sources],
            "totals": moved_totals}


def restore_merge(session: Session, org_id: str, audit_id: str,
                  actor: str | None = None) -> dict:
    """Restore a recorded merge.

    Moves back only records still pointing at the survivor; records
    reassigned or deleted since the merge are reported as conflicts and
    left untouched. Survivor field values are reverted only when they
    still equal the merged value.
    """
    from app.models import Contact, Lead

    audit = session.scalar(select(IdentityMergeAudit).where(
        IdentityMergeAudit.id == audit_id,
        IdentityMergeAudit.organization_id == org_id,
        IdentityMergeAudit.action == "merged"))
    if not audit:
        raise LookupError("Merge audit record not found.")
    detail = audit.detail or {}
    survivor_id = audit.identity_id
    survivor = session.get(Lead, survivor_id)
    models = _entries()
    restored: dict = {"records": 0, "sources": 0, "fields_reverted": 0}
    conflicts: list[dict] = []

    for src in detail.get("sources", []):
        src_id = src["source_id"]
        source_lead = session.get(Lead, src_id)
        if source_lead is None:
            conflicts.append({"source_id": src_id,
                              "issue": "source lead deleted"})
            continue
        for label, payload in (src.get("moved") or {}).items():
            if label == "contacts":
                for ca in payload:
                    c = session.get(Contact, ca["id"])
                    if c is None:
                        conflicts.append({"id": ca["id"],
                                          "issue": "contact deleted"})
                        continue
                    if ca.get("action") == "deactivated":
                        c.is_active = True
                        restored["records"] += 1
                    elif c.lead_id == survivor_id:
                        c.lead_id = src_id
                        restored["records"] += 1
                    else:
                        conflicts.append({"id": ca["id"],
                                          "issue": "contact reassigned since merge"})
                continue
            model = models.get(label)
            if model is None:
                continue
            for rid in payload:
                row = session.get(model, rid)
                if row is None:
                    conflicts.append({"id": rid,
                                      "issue": f"{label} record deleted"})
                    continue
                if getattr(row, "lead_id") != survivor_id:
                    conflicts.append({"id": rid,
                                      "issue": f"{label} record moved elsewhere"})
                    continue
                row.lead_id = src_id
                restored["records"] += 1
        snap = src.get("lead_snapshot") or {}
        if source_lead.merged_into_id == survivor_id:
            for f in _LEAD_FIELDS:
                if f in snap:
                    setattr(source_lead, f, snap[f])
            restored["sources"] += 1
        else:
            conflicts.append({"source_id": src_id,
                              "issue": "source lead modified since merge"})

    if survivor is not None:
        fields_before = (detail.get("survivor") or {}).get("fields_before") or {}
        for f, ch in fields_before.items():
            if f not in _LEAD_FIELDS:
                continue
            current = getattr(survivor, f, None)
            if current == ch.get("after"):
                setattr(survivor, f, ch.get("before"))
                restored["fields_reverted"] += 1
            elif current != ch.get("before"):
                conflicts.append({"field": f,
                                  "issue": "survivor field edited since merge"})

    _audit(session, org_id, survivor_id, "unmerged", actor,
           {"restored_from_audit": audit_id, "conflicts": conflicts})
    session.add(IdentityMergeAudit(
        organization_id=org_id, identity_id=survivor_id,
        action="merge_restored", actor_user_id=actor,
        detail={"restored_from_audit": audit_id,
                "restored": restored, "conflicts": conflicts}))
    session.commit()
    return {"audit_id": audit_id, "restored": restored,
            "conflicts": conflicts}


def dismiss_duplicate(session: Session, org_id: str, lead_a: str,
                      lead_b: str, actor: str | None = None) -> None:
    """Record a dismissed duplicate pair so it isn't re-suggested."""
    _audit(session, org_id, lead_a, "duplicate_dismissed", actor,
           {"pair": sorted([lead_a, lead_b])})
    session.commit()
