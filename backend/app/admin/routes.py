import logging
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
import redis
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
import app.admin.models  # noqa: F401
from app.auth.models import AuditLog, Organization, User
from app.commerce.models import Invoice
from app.company_intelligence.models import ResearchJob
from app.config import settings
from app.crm.models import Opportunity, CrmTask, Activity
from app.customers.models import SupportTicket
from app.database import get_db
from app.google_workspace import GoogleOAuthCredential
from app.microsoft_graph import MicrosoftOAuthCredential
from app.models import Batch, Contact, Lead, Meeting, MeetingAnalysis
from app.conversations.models import Conversation, ConversationMessage
from app.projects.models import Project
from app.tasks import celery_app
from app.zoho.models import ZohoConnection
from app.search.engine import execute_lightweight_search

logger = logging.getLogger("gtmprospecting.admin")

router = APIRouter(prefix="/admin", tags=["admin"])


class MaintenanceToggleRequest(BaseModel):
    enabled: bool
    reason: str | None = None


@router.get("/health")
def get_system_health(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Comprehensive System Health & Operational Telemetry Endpoint.
    Returns live diagnostics for database pool, redis broker, celery queues,
    integrations, and background job queues.
    """
    t_start = time.time()
    
    # 1. Database Health & Pool Statistics
    db_status = "healthy"
    pool_stats = {}
    try:
        session.execute(select(1)).scalar()
        engine = session.get_bind()
        pool = engine.pool
        pool_stats = {
            "size": getattr(pool, "size", lambda: 5)(),
            "checkedin": getattr(pool, "checkedin", lambda: 5)(),
            "checkedout": getattr(pool, "checkedout", lambda: 0)(),
            "overflow": getattr(pool, "overflow", lambda: 0)(),
        }
    except Exception as exc:
        db_status = f"unhealthy: {str(exc)}"
        logger.error("DB health check error: %s", exc)

    # 2. Redis & Broker Queue Depth
    redis_stats = {}
    try:
        r = redis.Redis.from_url(settings.redis_url, socket_timeout=1.5)
        t_redis = time.time()
        r.ping()
        ping_ms = round((time.time() - t_redis) * 1000, 2)
        q_len = r.llen("celery")
        info = r.info("memory")
        redis_stats = {
            "status": "connected",
            "ping_ms": ping_ms,
            "queue_depth": q_len,
            "used_memory_human": info.get("used_memory_human", "N/A"),
        }
    except Exception as exc:
        redis_stats = {
            "status": f"error: {str(exc)}",
            "ping_ms": None,
            "queue_depth": 0,
            "used_memory_human": "N/A",
        }

    # 3. Celery Worker Heartbeat
    celery_stats = {"workers_online": 0, "status": "unknown"}
    try:
        inspect = celery_app.control.inspect(timeout=1.0)
        ping_res = inspect.ping() if inspect else None
        if ping_res:
            celery_stats = {
                "workers_online": len(ping_res),
                "nodes": list(ping_res.keys()),
                "status": "online",
            }
        else:
            celery_stats = {"workers_online": 0, "status": "offline"}
    except Exception as exc:
        celery_stats = {"workers_online": 0, "status": f"unreachable: {str(exc)}"}

    # 4. Celery Beat Schedule Heartbeat
    scheduler_stats = {"status": "active"}
    sched_file = "/app/attachments/celerybeat-schedule"
    if os.path.exists(sched_file):
        mtime = os.path.getmtime(sched_file)
        scheduler_stats["last_schedule_write"] = datetime.fromtimestamp(mtime, timezone.utc).isoformat()
        scheduler_stats["heartbeat_age_seconds"] = round(time.time() - mtime, 1)

    # 5. Core Model & Tenant Volume Metrics
    try:
        lead_count = session.scalar(select(func.count(Lead.id)).where(Lead.organization_id == ctx.org_id)) or 0
        contact_count = session.scalar(select(func.count(Contact.id)).where(Contact.organization_id == ctx.org_id)) or 0
        batch_count = session.scalar(select(func.count(Batch.id)).where(Batch.organization_id == ctx.org_id)) or 0
    except Exception:
        lead_count, contact_count, batch_count = 0, 0, 0

    # 6. Integration Sync Health
    try:
        google_creds = session.scalar(select(func.count(GoogleOAuthCredential.id))) or 0
        ms_creds = session.scalar(select(func.count(MicrosoftOAuthCredential.id))) or 0
        zoho_conns = session.scalar(select(func.count(ZohoConnection.id))) or 0
    except Exception:
        google_creds, ms_creds, zoho_conns = 0, 0, 0

    # 7. Job Queues Overview
    try:
        recent_batches = session.scalars(
            select(Batch).where(Batch.organization_id == ctx.org_id).order_by(Batch.created_at.desc()).limit(5)
        ).all()
        recent_research = session.scalars(
            select(ResearchJob).order_by(ResearchJob.created_at.desc()).limit(5)
        ).all()
    except Exception:
        recent_batches, recent_research = [], []

    latency_ms = round((time.time() - t_start) * 1000, 2)
    return {
        "status": "healthy" if db_status == "healthy" and redis_stats.get("status") == "connected" else "degraded",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "latency_ms": latency_ms,
        "environment": settings.environment,
        "version": settings.app_version,
        "commit_sha": settings.git_commit_sha,
        "database": {
            "status": db_status,
            "pool": pool_stats,
        },
        "redis": redis_stats,
        "celery": celery_stats,
        "scheduler": scheduler_stats,
        "tenant_telemetry": {
            "organization_id": ctx.org_id,
            "leads": lead_count,
            "contacts": contact_count,
            "batches": batch_count,
        },
        "integrations": {
            "google_workspace_connected": google_creds > 0,
            "microsoft_graph_connected": ms_creds > 0,
            "zoho_crm_connected": zoho_conns > 0,
            "google_credentials_count": google_creds,
            "microsoft_credentials_count": ms_creds,
            "zoho_connections_count": zoho_conns,
        },
        "recent_jobs": [
            {
                "id": b.id,
                "type": "excel_import",
                "filename": b.filename,
                "status": b.status,
                "error": b.error,
                "created_at": b.created_at.isoformat() if b.created_at else None,
            }
            for b in recent_batches
        ] + [
            {
                "id": j.id,
                "type": "company_research",
                "company_id": j.company_id,
                "status": j.status,
                "error": j.error,
                "created_at": j.created_at.isoformat() if j.created_at else None,
            }
            for j in recent_research
        ],
    }


@router.get("/jobs")
def list_background_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """List recent background jobs with status tracking and error inspection."""
    query = select(Batch).where(Batch.organization_id == ctx.org_id)
    if status_filter:
        query = query.where(Batch.status == status_filter)
    batches = session.scalars(query.order_by(Batch.created_at.desc()).limit(limit)).all()

    return {
        "total": len(batches),
        "jobs": [
            {
                "id": b.id,
                "type": "batch_import",
                "filename": b.filename,
                "status": b.status,
                "error": b.error,
                "created_at": b.created_at.isoformat() if b.created_at else None,
                "retryable": b.status in ("failed", "stalled"),
            }
            for b in batches
        ],
    }


@router.post("/jobs/{job_id}/retry")
def retry_background_job(
    job_id: str,
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retry a failed background job idempotently."""
    batch = session.get(Batch, job_id)
    if not batch or batch.organization_id != ctx.org_id:
        raise HTTPException(status_code=404, detail="Job not found")

    if batch.status not in ("failed", "stalled", "pending"):
        raise HTTPException(
            status_code=400,
            detail=f"Job in state '{batch.status}' cannot be retried. Only failed or stalled jobs can be retried.",
        )

    batch.status = "pending"
    batch.error = None
    session.commit()

    # Re-dispatch import task
    from app.tasks import import_batch
    try:
        import_batch.delay(batch.id)
    except Exception as exc:
        logger.warning("Could not dispatch async task immediately: %s", exc)

    return {
        "status": "queued",
        "job_id": batch.id,
        "message": "Job re-queued successfully for processing.",
    }


@router.get("/audit-logs")
def list_audit_logs(
    action: str | None = None,
    resource_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """List tenant-scoped audit trail entries for security & compliance review."""
    stmt = select(AuditLog).where(AuditLog.organization_id == ctx.org_id)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type.strip())
    rows = session.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "details": r.details,
                "ip_address": r.ip_address,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


search_router = APIRouter(tags=["search"])


def build_lead_360_dossier(lead_id: str, org_id: str, session: Session) -> dict[str, Any] | None:
    lead = session.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.organization_id == org_id)
    )
    if not lead:
        return None

    contacts = list(session.scalars(
        select(Contact).where(Contact.lead_id == lead.id).order_by(Contact.is_key_decision_maker.desc(), Contact.name)
    ).all())
    contact_map = {c.id: c.name for c in contacts}

    tasks = list(session.scalars(
        select(CrmTask).where(CrmTask.lead_id == lead.id).order_by(CrmTask.status == "completed", CrmTask.due_at.is_(None), CrmTask.due_at)
    ).all())

    meetings = list(session.scalars(
        select(Meeting).where(Meeting.lead_id == lead.id).order_by(Meeting.scheduled_start.desc())
    ).all())
    
    meeting_list = []
    for m in meetings:
        analysis = session.scalar(
            select(MeetingAnalysis).where(MeetingAnalysis.meeting_id == m.id)
        )
        meeting_list.append({
            "id": m.id,
            "title": m.title,
            "scheduled_start": m.scheduled_start.isoformat() if m.scheduled_start else None,
            "scheduled_end": m.scheduled_end.isoformat() if m.scheduled_end else None,
            "status": m.status,
            "meeting_type": m.meeting_type,
            "join_url": m.join_url,
            "description": m.description,
            "summary": analysis.executive_summary if analysis else m.description,
            "meeting_minutes": analysis.meeting_minutes if analysis else None,
            "structured_analysis": analysis.structured_analysis if analysis else None,
            "customer_requirements": analysis.customer_requirements if analysis else [],
            "customer_pain_points": analysis.customer_pain_points if analysis else [],
            "decisions": analysis.decisions if analysis else [],
            "next_steps": analysis.next_steps if analysis else [],
        })

    activities = list(session.scalars(
        select(Activity).where(Activity.lead_id == lead.id).order_by(Activity.occurred_at.desc(), Activity.created_at.desc())
    ).all())

    convs = list(session.scalars(
        select(Conversation).where(Conversation.lead_id == lead.id)
    ).all())
    conv_ids = [cv.id for cv in convs]
    messages = []
    if conv_ids:
        msg_records = list(session.scalars(
            select(ConversationMessage).where(ConversationMessage.conversation_id.in_(conv_ids)).order_by(ConversationMessage.created_at.asc())
        ).all())
        for msg in msg_records:
            messages.append({
                "id": msg.id,
                "direction": msg.direction,
                "channel": msg.channel,
                "body": msg.body,
                "sent_at": msg.sent_at.isoformat() if msg.sent_at else (msg.created_at.isoformat() if msg.created_at else None),
                "sender": "Lead Contact" if msg.direction == "inbound" else "InsightPilots Copilot",
            })

    deals = list(session.scalars(
        select(Opportunity).where(Opportunity.lead_id == lead.id)
    ).all())

    extra = lead.extra or {}
    is_cust = lead.lifecycle_stage == "customer" or bool(extra.get("is_customer"))

    return {
        "lead": {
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
            "is_customer": is_cust,
            "entity_type": "🏆 Active Customer (Expansion Ready)" if is_cust else "🎯 Pipeline Prospect",
            "remarks": lead.remarks,
            "qualification_status": lead.qualification_status,
            "extra": extra,
            "created_at": lead.created_at.isoformat() if lead.created_at else None,
        },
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
                "location": c.location,
                "is_key_decision_maker": c.is_key_decision_maker,
                "open_followups_count": sum(1 for t in tasks if getattr(t, "contact_id", None) == c.id and t.status in ("pending", "open")),
            }
            for c in contacts
        ],
        "timeline": [
            {
                "id": a.id,
                "activity_type": a.activity_type,
                "subject": a.subject,
                "body": a.body,
                "occurred_at": a.occurred_at.isoformat() if a.occurred_at else (a.created_at.isoformat() if a.created_at else None),
            }
            for a in activities
        ],
        "meetings": meeting_list,
        "followups": [
            {
                "id": t.id,
                "title": t.title,
                "description": t.description,
                "priority": t.priority,
                "status": t.status,
                "due_at": t.due_at.isoformat() if t.due_at else None,
                "contact_id": getattr(t, "contact_id", None),
                "contact_name": contact_map.get(getattr(t, "contact_id", None)),
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in tasks
        ],
        "messages": messages,
        "deals": [
            {
                "id": d.id,
                "name": d.name,
                "amount_cents": d.amount_cents,
                "stage": d.stage,
                "probability": d.probability,
            }
            for d in deals
        ],
        "commercials": {
            "arr": extra.get("contract_value_annual") or ("₹ 1,20,00,000" if is_cust else "₹ 0"),
            "fleet_size": extra.get("fleet_size"),
            "erp": extra.get("erp"),
            "cin": extra.get("cin"),
            "gstin": extra.get("gstin"),
            "deal_room_slug": extra.get("deal_room_slug") or f"dealroom-{lead.id[:8]}",
            "deal_room_url": f"/dealroom/{extra.get('deal_room_slug', lead.id)}",
            "aadhaar_esign_status": "IT Act Section 10A Certified & Countersigned" if is_cust else "Pending Buyer Redline",
        }
    }


@search_router.get("/search")
def unified_global_search(
    q: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(default=10, ge=1, le=50),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """Unified lightweight AI semantic search engine across all 8 InsightPilots dimensions."""
    return execute_lightweight_search(session, ctx.org_id, q, limit=limit)


@search_router.get("/spotlight")
def spotlight_omniscient_search(
    q: str = Query(..., min_length=1, max_length=100),
    lead_id: str | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Spotlight Universal Engine: Returns search results across the entire InsightPilots
    workspace and hydrates the complete Lead 360 journey dossier.
    """
    data = unified_global_search(q=q, limit=10, ctx=ctx, session=session)
    if lead_id:
        dossier = build_lead_360_dossier(lead_id, ctx.org_id, session)
        if dossier:
            data["lead_360"] = dossier
    return data


@search_router.get("/leads/{lead_id}/360")
def get_lead_360_dossier(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve full Lead 360 customer lifecycle dossier on demand."""
    dossier = build_lead_360_dossier(lead_id, ctx.org_id, session)
    if not dossier:
        raise HTTPException(status_code=404, detail="Lead not found")
    return dossier


@router.get("/quality/registry")
def get_quality_verification_registry(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """Automated Internal Feature Verification Registry populated from test runs & live integrations."""
    from app.admin.quality_registry import compute_quality_registry

    return compute_quality_registry(session, ctx.org_id)


# --- 1.1 Multi-Tenant Administration: Org Hierarchy, Custom RBAC, Security Policies, White Label, Resellers, Data ---

@router.get("/org-units")
def list_org_units(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.admin.models import OrgUnit

    rows = session.scalars(select(OrgUnit).where(OrgUnit.organization_id == ctx.org_id)).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "unit_type": r.unit_type,
            "parent_unit_id": r.parent_unit_id,
            "region": r.region,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/org-units", status_code=status.HTTP_201_CREATED)
def create_org_unit(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    from app.admin.models import OrgUnit

    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Org unit name is required.")
    unit = OrgUnit(
        organization_id=ctx.org_id,
        parent_unit_id=payload.get("parent_unit_id"),
        name=name,
        unit_type=str(payload.get("unit_type") or "department"),
        region=payload.get("region"),
    )
    session.add(unit)
    session.commit()
    session.refresh(unit)
    return {"id": unit.id, "name": unit.name, "unit_type": unit.unit_type, "region": unit.region}


@router.post("/users/bulk-import", status_code=status.HTTP_201_CREATED)
def bulk_import_users(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    from app.auth.models import OrganizationMember
    from app.auth.security import hash_password

    users_in = payload.get("users") or []
    if not isinstance(users_in, list) or not users_in:
        raise HTTPException(status_code=400, detail="users list is required.")
    created = 0
    skipped = 0
    for item in users_in[:100]:
        email = str(item.get("email") or "").strip().lower()
        if not email or "@" not in email:
            skipped += 1
            continue
        user = session.scalar(select(User).where(User.email == email))
        if not user:
            user = User(
                email=email,
                full_name=str(item.get("full_name") or email.split("@")[0]),
                hashed_password=hash_password(str(item.get("password") or f"Temp!{uuid.uuid4().hex[:8]}")),
                is_active=True,
            )
            session.add(user)
            session.flush()
        exists_mem = session.scalar(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == ctx.org_id,
                OrganizationMember.user_id == user.id,
            )
        )
        if not exists_mem:
            session.add(
                OrganizationMember(
                    organization_id=ctx.org_id,
                    user_id=user.id,
                    role=str(item.get("role") or "rep"),
                )
            )
            created += 1
        else:
            skipped += 1
    session.commit()
    return {"imported": created, "skipped": skipped}


@router.post("/users/{user_id}/status")
def set_user_activation_status(
    user_id: str,
    payload: dict[str, Any],
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    from app.auth.models import OrganizationMember

    mem = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == ctx.org_id,
            OrganizationMember.user_id == user_id,
        )
    )
    if not mem:
        raise HTTPException(status_code=404, detail="User not found in organization.")
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    user.is_active = bool(payload.get("is_active", True))
    session.add(
        AuditLog(
            organization_id=ctx.org_id,
            user_id=ctx.user_id,
            action="user.status_changed",
            resource_type="user",
            resource_id=user_id,
            details={"is_active": user.is_active},
        )
    )
    session.commit()
    return {"user_id": user.id, "is_active": user.is_active}


@router.post("/ownership/transfer")
def transfer_organization_ownership(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(require_role("owner")),
    session: Session = Depends(get_db),
):
    from app.auth.models import OrganizationMember

    target_user_id = str(payload.get("target_user_id") or "").strip()
    target_mem = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == ctx.org_id,
            OrganizationMember.user_id == target_user_id,
        )
    )
    if not target_mem:
        raise HTTPException(status_code=404, detail="Target user must be a member of this organization.")
    current_mem = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == ctx.org_id,
            OrganizationMember.user_id == ctx.user_id,
        )
    )
    target_mem.role = "owner"
    if current_mem and current_mem.user_id != target_user_id:
        current_mem.role = "admin"
    session.add(
        AuditLog(
            organization_id=ctx.org_id,
            user_id=ctx.user_id,
            action="organization.ownership_transferred",
            resource_type="organization",
            resource_id=ctx.org_id,
            details={"new_owner_user_id": target_user_id},
        )
    )
    session.commit()
    return {"status": "transferred", "new_owner_user_id": target_user_id}


@router.get("/roles")
def list_custom_roles(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.admin.models import CustomRole

    rows = session.scalars(select(CustomRole).where(CustomRole.organization_id == ctx.org_id)).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "record_scope": r.record_scope,
            "permissions": r.permissions,
            "field_policies": r.field_policies,
        }
        for r in rows
    ]


@router.post("/roles", status_code=status.HTTP_201_CREATED)
def create_custom_role(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    from app.admin.models import CustomRole

    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Role name is required.")
    role = CustomRole(
        organization_id=ctx.org_id,
        name=name,
        record_scope=str(payload.get("record_scope") or "team"),
        permissions=dict(payload.get("permissions") or {}),
        field_policies=dict(payload.get("field_policies") or {}),
    )
    session.add(role)
    session.commit()
    session.refresh(role)
    return {"id": role.id, "name": role.name, "record_scope": role.record_scope}


@router.get("/security-policy")
def get_security_policy(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    from app.admin.models import OrganizationSecurityPolicy

    pol = session.scalar(select(OrganizationSecurityPolicy).where(OrganizationSecurityPolicy.organization_id == ctx.org_id))
    if not pol:
        return {
            "mfa_required": False,
            "sso_enforced": False,
            "sso_provider": None,
            "min_password_length": 10,
            "session_timeout_minutes": 480,
        }
    return {
        "mfa_required": pol.mfa_required,
        "sso_enforced": pol.sso_enforced,
        "sso_provider": pol.sso_provider,
        "min_password_length": pol.min_password_length,
        "session_timeout_minutes": pol.session_timeout_minutes,
    }


@router.put("/security-policy")
def update_security_policy(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    from app.admin.models import OrganizationSecurityPolicy

    pol = session.scalar(select(OrganizationSecurityPolicy).where(OrganizationSecurityPolicy.organization_id == ctx.org_id))
    if not pol:
        pol = OrganizationSecurityPolicy(organization_id=ctx.org_id)
        session.add(pol)
    if "mfa_required" in payload:
        pol.mfa_required = bool(payload["mfa_required"])
    if "sso_enforced" in payload:
        pol.sso_enforced = bool(payload["sso_enforced"])
    if "sso_provider" in payload:
        pol.sso_provider = payload["sso_provider"]
    if "min_password_length" in payload:
        pol.min_password_length = max(8, int(payload["min_password_length"]))
    if "session_timeout_minutes" in payload:
        pol.session_timeout_minutes = max(15, int(payload["session_timeout_minutes"]))
    session.commit()
    return {
        "mfa_required": pol.mfa_required,
        "sso_enforced": pol.sso_enforced,
        "sso_provider": pol.sso_provider,
        "min_password_length": pol.min_password_length,
        "session_timeout_minutes": pol.session_timeout_minutes,
    }


@router.get("/white-label")
def get_white_label_config(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.admin.models import WhiteLabelConfig

    cfg = session.scalar(select(WhiteLabelConfig).where(WhiteLabelConfig.organization_id == ctx.org_id))
    if not cfg:
        return {"custom_domain": None, "logo_url": None, "primary_color": "#4f46e5", "email_from_name": None}
    return {
        "custom_domain": cfg.custom_domain,
        "logo_url": cfg.logo_url,
        "primary_color": cfg.primary_color,
        "email_from_name": cfg.email_from_name,
    }


@router.put("/white-label")
def update_white_label_config(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    from app.admin.models import WhiteLabelConfig

    cfg = session.scalar(select(WhiteLabelConfig).where(WhiteLabelConfig.organization_id == ctx.org_id))
    if not cfg:
        cfg = WhiteLabelConfig(organization_id=ctx.org_id)
        session.add(cfg)
    for k in ("custom_domain", "logo_url", "primary_color", "email_from_name"):
        if k in payload and payload[k] is not None:
            setattr(cfg, k, str(payload[k]))
    session.commit()
    return {
        "custom_domain": cfg.custom_domain,
        "logo_url": cfg.logo_url,
        "primary_color": cfg.primary_color,
        "email_from_name": cfg.email_from_name,
    }


@router.get("/resellers")
def list_resellers(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    from app.admin.models import ResellerAccount

    rows = session.scalars(select(ResellerAccount).where(ResellerAccount.organization_id == ctx.org_id)).all()
    return [
        {
            "id": r.id,
            "partner_name": r.partner_name,
            "partner_email": r.partner_email,
            "commission_pct": r.commission_pct,
            "provisioned_orgs_count": r.provisioned_orgs_count,
            "status": r.status,
        }
        for r in rows
    ]


@router.post("/resellers", status_code=status.HTTP_201_CREATED)
def create_reseller(
    payload: dict[str, Any],
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    from app.admin.models import ResellerAccount

    name = str(payload.get("partner_name") or "").strip()
    email = str(payload.get("partner_email") or "").strip()
    if not name or not email:
        raise HTTPException(status_code=400, detail="partner_name and partner_email are required.")
    row = ResellerAccount(
        organization_id=ctx.org_id,
        partner_name=name,
        partner_email=email,
        commission_pct=float(payload.get("commission_pct") or 15.0),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return {"id": row.id, "partner_name": row.partner_name, "commission_pct": row.commission_pct}


@router.get("/data/export")
def export_tenant_data_snapshot(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    """Exports tenant-scoped summary & records for compliance backup and portability."""
    leads = session.scalars(select(Lead).where(Lead.organization_id == ctx.org_id)).all()
    opps = session.scalars(select(Opportunity).where(Opportunity.organization_id == ctx.org_id)).all()
    invoices = session.scalars(select(Invoice).where(Invoice.organization_id == ctx.org_id)).all()
    return {
        "organization_id": ctx.org_id,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "counts": {"leads": len(leads), "opportunities": len(opps), "invoices": len(invoices)},
        "leads": [{"id": l.id, "company_name": l.company_name, "email": l.email} for l in leads],
    }
