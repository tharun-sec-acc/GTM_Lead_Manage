"""Unified customer-context API — identity, timeline, context, facts,
briefings, signals, notes. All org-scoped via TenantContext."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.database import get_db
from app.customer import service

router = APIRouter(prefix="/customer", tags=["Customer Context"])


class IdentityResolveRequest(BaseModel):
    channel: str = Field(..., max_length=20)
    address: str = Field(..., max_length=320)
    display_name: str | None = Field(default=None, max_length=300)


class IdentityLinkRequest(BaseModel):
    lead_id: str
    contact_id: str | None = None


class FactCreateRequest(BaseModel):
    lead_id: str
    fact_type: str = Field(..., max_length=60)
    fact_text: str = Field(..., max_length=4000)
    source_type: str | None = Field(default=None, max_length=40)
    source_id: str | None = Field(default=None, max_length=64)
    evidence: str | None = Field(default=None, max_length=4000)
    confidence: float | None = Field(default=None, ge=0, le=1)
    status: str = Field(default="human_confirmed", max_length=20)


class NoteCreateRequest(BaseModel):
    lead_id: str
    contact_id: str | None = None
    subject: str = Field(..., max_length=300)
    body: str | None = Field(default=None, max_length=8000)
    category: str = Field(default="general", max_length=40)
    visibility: str = Field(default="organization", max_length=20)


class NoteUpdateRequest(BaseModel):
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=8000)
    category: str | None = Field(default=None, max_length=40)
    pinned: bool | None = None


def _err(exc: Exception):
    if isinstance(exc, LookupError):
        raise HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=422, detail=str(exc))
    raise exc


# ------------------------------------------------------------ identities --

@router.post("/identities/resolve")
def resolve_identity(
    data: IdentityResolveRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get-or-create a communication identity; deterministic CRM link when
    unambiguous. Ambiguous matches return status='ambiguous' for review."""
    try:
        identity = service.resolve_identity(
            db, tenant.organization_id, data.channel, data.address,
            source="api_lookup", display_name=data.display_name)
        db.commit()
        db.refresh(identity)
        return identity
    except Exception as exc:
        _err(exc)


@router.get("/identities")
def list_identities(
    status_filter: str | None = Query(default=None, alias="status"),
    channel: str | None = None,
    lead_id: str | None = None,
    unresolved_only: bool = False,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.customer.models import CommunicationIdentity
    q = select(CommunicationIdentity).where(
        CommunicationIdentity.organization_id == tenant.organization_id)
    if status_filter:
        q = q.where(CommunicationIdentity.status == status_filter)
    if channel:
        q = q.where(CommunicationIdentity.channel == channel)
    if lead_id:
        q = q.where(CommunicationIdentity.lead_id == lead_id)
    if unresolved_only:
        q = q.where(CommunicationIdentity.status.in_(
            ["unresolved", "ambiguous"]))
    return list(db.scalars(q.order_by(
        CommunicationIdentity.last_seen_at.desc()).limit(200)).all())


@router.post("/identities/{identity_id}/link")
def link_identity(
    identity_id: str,
    data: IdentityLinkRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    try:
        return service.link_identity(
            db, tenant.organization_id, identity_id, data.lead_id,
            data.contact_id, actor=tenant.user_id)
    except Exception as exc:
        _err(exc)


@router.post("/identities/{identity_id}/unlink")
def unlink_identity(
    identity_id: str,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    try:
        return service.unlink_identity(
            db, tenant.organization_id, identity_id, actor=tenant.user_id)
    except Exception as exc:
        _err(exc)


# -------------------------------------------------------------- timeline --

@router.get("/leads/{lead_id}/timeline")
def customer_timeline(
    lead_id: str,
    contact_id: str | None = None,
    limit: int = Query(default=100, le=500),
    before: datetime | None = None,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.customer_timeline(
        db, tenant.organization_id, lead_id=lead_id, contact_id=contact_id,
        limit=limit, before=before)


@router.get("/leads/{lead_id}/context")
def customer_context(
    lead_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    try:
        return service.customer_context(db, tenant.organization_id, lead_id)
    except Exception as exc:
        _err(exc)


@router.get("/leads/{lead_id}/signals")
def customer_signals(
    lead_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return {"lead_id": lead_id,
            "signals": service.attention_signals(
                db, tenant.organization_id, lead_id)}


# -------------------------------------------------------------- briefing --

@router.get("/leads/{lead_id}/briefing")
def get_briefing(
    lead_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    briefing = service.latest_briefing(db, tenant.organization_id, lead_id)
    if not briefing:
        return {"briefing": None, "stale": True}
    return {"briefing": {
        "version": briefing.version, "content": briefing.content,
        "generated_by": briefing.generated_by,
        "generated_at": briefing.generated_at,
        "source_hash": briefing.source_hash,
    }, "stale": False}


@router.post("/leads/{lead_id}/briefing/refresh", status_code=201)
def refresh_briefing(
    lead_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    try:
        briefing = service.generate_briefing(
            db, tenant.organization_id, lead_id, use_ai=True)
        return {"version": briefing.version, "content": briefing.content,
                "generated_by": briefing.generated_by,
                "generated_at": briefing.generated_at}
    except Exception as exc:
        _err(exc)


# ----------------------------------------------------------------- facts --

@router.get("/leads/{lead_id}/facts")
def list_facts(
    lead_id: str,
    include_superseded: bool = False,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.customer.models import CustomerFact
    q = select(CustomerFact).where(
        CustomerFact.organization_id == tenant.organization_id,
        CustomerFact.lead_id == lead_id)
    if not include_superseded:
        q = q.where(CustomerFact.status != "superseded")
    return list(db.scalars(q.order_by(
        CustomerFact.created_at.desc()).limit(200)).all())


@router.post("/facts", status_code=201)
def create_fact(
    data: FactCreateRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    try:
        return service.add_fact(
            db, tenant.organization_id, lead_id=data.lead_id,
            fact_type=data.fact_type, fact_text=data.fact_text,
            source_type=data.source_type, source_id=data.source_id,
            evidence=data.evidence, confidence=data.confidence,
            status=data.status, actor=tenant.user_id)
    except Exception as exc:
        _err(exc)


@router.post("/facts/{fact_id}/confirm")
def confirm_fact(
    fact_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    try:
        return service.confirm_fact(db, tenant.organization_id, fact_id,
                                    tenant.user_id)
    except Exception as exc:
        _err(exc)


@router.post("/facts/{fact_id}/dispute")
def dispute_fact(
    fact_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    try:
        return service.dispute_fact(db, tenant.organization_id, fact_id,
                                    tenant.user_id)
    except Exception as exc:
        _err(exc)


# ----------------------------------------------------------------- notes --

def _note_to_item(a) -> dict:
    meta = a.activity_metadata or {}
    return {
        "id": a.id, "subject": a.subject, "body": a.body,
        "category": meta.get("category", "general"),
        "pinned": bool(meta.get("pinned")),
        "visibility": meta.get("visibility", "organization"),
        "author_id": a.owner_id, "occurred_at": a.occurred_at,
        "edited_at": meta.get("edited_at"),
        "edit_history": meta.get("edit_history", []),
    }


@router.get("/leads/{lead_id}/notes")
def list_notes(
    lead_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.crm.models import Activity
    notes = db.scalars(select(Activity).where(
        Activity.organization_id == tenant.organization_id,
        Activity.lead_id == lead_id,
        Activity.activity_type == "note",
    ).order_by(Activity.occurred_at.desc()).limit(100)).all()
    # Visibility filter: 'personal' notes only visible to author.
    visible = [n for n in notes
               if (n.activity_metadata or {}).get("visibility", "organization")
               != "personal"
               or n.owner_id == tenant.user_id]
    return [_note_to_item(n) for n in visible]


@router.post("/notes", status_code=201)
def create_note(
    data: NoteCreateRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    from app.crm.models import Activity
    note = Activity(
        organization_id=tenant.organization_id,
        lead_id=data.lead_id, contact_id=data.contact_id,
        owner_id=tenant.user_id, activity_type="note",
        subject=data.subject, body=data.body,
        activity_metadata={
            "category": data.category, "pinned": False,
            "visibility": data.visibility,
            "source": "customer_workspace",
        })
    db.add(note)
    db.commit()
    db.refresh(note)
    return _note_to_item(note)


@router.patch("/notes/{note_id}")
def update_note(
    note_id: str,
    data: NoteUpdateRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    from app.crm.models import Activity
    note = db.scalar(select(Activity).where(
        Activity.id == note_id,
        Activity.organization_id == tenant.organization_id,
        Activity.activity_type == "note"))
    if not note:
        raise HTTPException(status_code=404, detail="Note not found.")
    meta = dict(note.activity_metadata or {})
    # Only author or admin may edit.
    if note.owner_id != tenant.user_id and tenant.role not in (
            "admin", "owner", "manager"):
        raise HTTPException(status_code=403, detail="Cannot edit this note.")
    if data.subject is not None:
        note.subject = data.subject
    if data.body is not None:
        note.body = data.body
    if data.category is not None:
        meta["category"] = data.category
    if data.pinned is not None:
        meta["pinned"] = data.pinned
    history = list(meta.get("edit_history") or [])
    history.append({"at": datetime.now().isoformat(), "by": tenant.user_id})
    meta["edit_history"] = history[-20:]
    meta["edited_at"] = datetime.now().isoformat()
    note.activity_metadata = meta
    db.commit()
    db.refresh(note)
    return _note_to_item(note)


@router.delete("/notes/{note_id}")
def delete_note(
    note_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    from app.crm.models import Activity
    note = db.scalar(select(Activity).where(
        Activity.id == note_id,
        Activity.organization_id == tenant.organization_id,
        Activity.activity_type == "note"))
    if not note:
        raise HTTPException(status_code=404, detail="Note not found.")
    if note.owner_id != tenant.user_id and tenant.role not in (
            "admin", "owner", "manager"):
        raise HTTPException(status_code=403, detail="Cannot delete this note.")
    db.delete(note)
    db.commit()
    return {"deleted": True}


# ------------------------------------------------------- merge / dedupe --
from app.customer import merge as merge_service  # noqa: E402


class MergePreviewRequest(BaseModel):
    survivor_lead_id: str
    source_lead_ids: list[str] = Field(..., min_length=1, max_length=20)


class MergeExecuteRequest(BaseModel):
    survivor_lead_id: str
    source_lead_ids: list[str] = Field(..., min_length=1, max_length=20)
    field_overrides: dict[str, str | None] = Field(default_factory=dict)


class DismissDuplicateRequest(BaseModel):
    other_lead_id: str


@router.get("/leads/{lead_id}/duplicates")
def duplicate_candidates(
    lead_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    try:
        return merge_service.duplicate_candidates(
            db, tenant.organization_id, lead_id)
    except Exception as exc:
        _err(exc)


@router.post("/leads/{lead_id}/duplicates/{other_lead_id}/dismiss")
def dismiss_duplicate(
    lead_id: str,
    other_lead_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    merge_service.dismiss_duplicate(
        db, tenant.organization_id, lead_id, other_lead_id,
        actor=tenant.user_id)
    return {"dismissed": True}


@router.post("/leads/merge-preview")
def merge_preview(
    data: MergePreviewRequest,
    tenant: TenantContext = Depends(require_role("manager")),
    db: Session = Depends(get_db),
):
    try:
        return merge_service.merge_preview(
            db, tenant.organization_id, data.survivor_lead_id,
            data.source_lead_ids)
    except Exception as exc:
        _err(exc)


@router.post("/leads/merge")
def merge_execute(
    data: MergeExecuteRequest,
    tenant: TenantContext = Depends(require_role("manager")),
    db: Session = Depends(get_db),
):
    try:
        return merge_service.merge_customer_records(
            db, tenant.organization_id, data.survivor_lead_id,
            data.source_lead_ids, actor=tenant.user_id,
            field_overrides=data.field_overrides)
    except Exception as exc:
        _err(exc)


@router.get("/merges")
def list_merges(
    tenant: TenantContext = Depends(require_role("manager")),
    db: Session = Depends(get_db),
):
    from app.customer.models import IdentityMergeAudit
    rows = db.scalars(select(IdentityMergeAudit).where(
        IdentityMergeAudit.organization_id == tenant.organization_id,
        IdentityMergeAudit.action.in_(
            ["merged", "merge_restored", "unmerged"])).order_by(
        IdentityMergeAudit.created_at.desc()).limit(100)).all()
    return [{"id": a.id, "identity_id": a.identity_id, "action": a.action,
             "actor_user_id": a.actor_user_id, "detail": a.detail,
             "created_at": a.created_at} for a in rows]


@router.post("/merges/{audit_id}/restore")
def restore_merge(
    audit_id: str,
    tenant: TenantContext = Depends(require_role("manager")),
    db: Session = Depends(get_db),
):
    try:
        return merge_service.restore_merge(
            db, tenant.organization_id, audit_id, actor=tenant.user_id)
    except Exception as exc:
        _err(exc)
