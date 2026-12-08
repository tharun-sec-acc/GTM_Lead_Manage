from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.database import get_db
from app.customers.schemas import (
    TicketCreate,
    TicketResponse,
    TicketMessageCreate,
    TicketMessageResponse,
    CustomerHealthUpdate,
    CustomerHealthResponse,
    OnboardingTaskCreate,
    OnboardingTaskResponse,
    PortalSessionCreate,
    PortalSessionResponse,
    PublicTicketSubmitRequest,
    PublicTicketTrackResponse,
    CSATSubmitRequest,
    TicketStatsResponse,
    TicketStatusUpdateRequest,
    TicketAssignRequest,
)
from app.customers import service
from app.customers.models import CustomerPortalSession, SupportTicket, OnboardingTask
from app.commerce.models import Invoice, Quote
from app.projects.models import Project

router = APIRouter(prefix="/customers", tags=["Customers, Support & Portals"])


# --- Support Desk & Public Portals ---
@router.get("/tickets/stats", response_model=TicketStatsResponse)
def get_ticket_stats(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Support desk KPI summary: volume, active queues, SLA breaches, and CSAT."""
    return service.get_support_stats(db, tenant.organization_id)


@router.get("/tickets", response_model=list[TicketResponse])
def get_tickets(
    query: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    category: str | None = None,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List and filter support tickets by search query, status, priority, or category."""
    return service.search_and_filter_tickets(
        db,
        org_id=tenant.organization_id,
        query=query,
        status=status,
        priority=priority,
        category=category,
    )


@router.post("/tickets", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_ticket(
    data: TicketCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.create_ticket(db, tenant.organization_id, data)


@router.get("/tickets/{ticket_id}", response_model=TicketResponse)
def get_ticket_details(
    ticket_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Retrieve full support ticket details including message thread history."""
    return service.get_ticket_details(db, tenant.organization_id, ticket_id)


@router.post("/tickets/{ticket_id}/status", response_model=TicketResponse)
def update_ticket_status(
    ticket_id: str,
    data: TicketStatusUpdateRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Update support ticket status (open, in_progress, pending, resolved, closed)."""
    return service.update_ticket_status(db, tenant.organization_id, ticket_id, data.status, data.note)


@router.post("/tickets/{ticket_id}/assign", response_model=TicketResponse)
def assign_ticket(
    ticket_id: str,
    data: TicketAssignRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Assign ticket to a support representative."""
    return service.assign_ticket(db, tenant.organization_id, ticket_id, data.assigned_to_id)


@router.post("/tickets/{ticket_id}/messages", response_model=TicketMessageResponse)
def add_ticket_message(
    ticket_id: str,
    data: TicketMessageCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.add_ticket_message(
        db,
        org_id=tenant.organization_id,
        ticket_id=ticket_id,
        sender_type="agent",
        sender_email=tenant.role or "support@zyrotek.com",
        body=data.body,
        is_internal=data.is_internal,
    )


@router.post("/tickets/{ticket_id}/resolve", response_model=TicketResponse)
def resolve_ticket(
    ticket_id: str,
    csat_score: int | None = None,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.resolve_ticket(db, tenant.organization_id, ticket_id, csat_score)


# --- Public Client Portal Endpoints (Unauthenticated / Magic Link) ---
@router.post("/tickets/public/submit", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def submit_public_ticket(
    data: PublicTicketSubmitRequest,
    db: Session = Depends(get_db),
):
    """External client portal ticket submission with automated acknowledgment email."""
    return service.submit_public_ticket(db, data)


@router.get("/tickets/public/track", response_model=PublicTicketTrackResponse)
def track_public_ticket(
    ticket_number: str,
    email: str | None = None,
    db: Session = Depends(get_db),
):
    """Live ticket status tracking and message thread inspection for clients."""
    return service.track_public_ticket(db, ticket_number, email)


@router.post("/tickets/public/csat", response_model=TicketResponse)
def submit_public_csat(
    data: CSATSubmitRequest,
    db: Session = Depends(get_db),
):
    """External client CSAT satisfaction rating submission (1 to 5 stars)."""
    return service.record_csat_rating(db, data.ticket_number, data.score, data.feedback)


@router.post("/tickets/public/{ticket_number}/reply", response_model=TicketMessageResponse)
def add_public_customer_reply(
    ticket_number: str,
    data: TicketMessageCreate,
    customer_email: str | None = None,
    db: Session = Depends(get_db),
):
    """Allow client to submit follow-up replies directly from the tracking portal."""
    return service.add_public_customer_reply(db, ticket_number, data.body, customer_email)


# --- Customer Health & Retention ---
@router.get("/health", response_model=list[CustomerHealthResponse])
def get_health_records(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.list_health_records(db, tenant.organization_id)


@router.post("/health", response_model=CustomerHealthResponse)
def update_health_record(
    data: CustomerHealthUpdate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.upsert_health_record(db, tenant.organization_id, data)


# --- Onboarding Checklists ---
@router.get("/onboarding/{lead_id}", response_model=list[OnboardingTaskResponse])
def get_onboarding_tasks(
    lead_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.list_onboarding_tasks(db, tenant.organization_id, lead_id)


@router.post("/onboarding", response_model=OnboardingTaskResponse, status_code=status.HTTP_201_CREATED)
def create_onboarding_task(
    data: OnboardingTaskCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.create_onboarding_task(db, tenant.organization_id, data)


@router.post("/onboarding/{task_id}/toggle", response_model=OnboardingTaskResponse)
def toggle_onboarding_task(
    task_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.toggle_onboarding_task(db, tenant.organization_id, task_id)


# --- Customer Portal Access ---
@router.post("/portal-sessions", response_model=PortalSessionResponse, status_code=status.HTTP_201_CREATED)
def create_portal_session(
    data: PortalSessionCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.create_portal_session(db, tenant.organization_id, data)


@router.get("/portal/{access_token}")
def get_portal_view(access_token: str, db: Session = Depends(get_db)):
    """Public customer portal endpoint authenticated via token."""
    session = db.scalar(
        select(CustomerPortalSession).where(
            CustomerPortalSession.access_token == access_token,
            CustomerPortalSession.is_active == True,
        )
    )
    if not session:
        raise HTTPException(status_code=404, detail="Invalid or expired customer portal session.")

    # Fetch associated records for this lead
    tickets = list(db.scalars(
        select(SupportTicket).where(SupportTicket.lead_id == session.lead_id)
    ).all())
    onboarding = list(db.scalars(
        select(OnboardingTask).where(OnboardingTask.lead_id == session.lead_id)
    ).all())
    quotes = list(db.scalars(
        select(Quote).where(Quote.lead_id == session.lead_id)
    ).all())
    invoices = list(db.scalars(
        select(Invoice).where(Invoice.customer_email == session.customer_email)
    ).all())
    projects = list(db.scalars(
        select(Project).where(Project.lead_id == session.lead_id)
    ).all())

    return {
        "customer_email": session.customer_email,
        "organization_id": session.organization_id,
        "lead_id": session.lead_id,
        "tickets": [{"id": t.id, "number": t.ticket_number, "subject": t.subject, "status": t.status} for t in tickets],
        "onboarding": [{"id": o.id, "title": o.title, "status": o.status} for o in onboarding],
        "quotes": [{"id": q.id, "number": q.quote_number, "title": q.title, "total": q.total_amount, "status": q.status} for q in quotes],
        "invoices": [{"id": i.id, "number": i.invoice_number, "total": i.total_amount, "status": i.status} for i in invoices],
        "projects": [{"id": p.id, "name": p.name, "status": p.status, "budget": p.budget} for p in projects],
    }


@router.post("/portal/{access_token}/tickets", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def submit_portal_ticket(
    access_token: str,
    subject: str,
    description: str,
    priority: str = "medium",
    db: Session = Depends(get_db),
):
    """External customer support ticket creation directly from client portal."""
    portal_session = db.scalar(
        select(CustomerPortalSession).where(
            CustomerPortalSession.access_token == access_token,
            CustomerPortalSession.is_active == True,
        )
    )
    if not portal_session:
        raise HTTPException(status_code=404, detail="Invalid or expired customer portal session.")

    ticket_data = TicketCreate(
        lead_id=portal_session.lead_id,
        contact_email=portal_session.customer_email,
        subject=subject,
        description=description,
        priority=priority,
    )
    return service.create_ticket(db, portal_session.organization_id, ticket_data)


@router.get("/{lead_id}/commercial-360")
def get_lead_commercial_360(
    lead_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Unified Commercial 360 record: Lead, Contacts, Deals, Quotes, Invoices, Tickets, Health, Timeline."""
    return service.get_commercial_360(db, tenant.organization_id, lead_id)


# --- 1.15 Knowledge Base, AI Support Agent, Incidents, Feedback, Escalations & Support Analytics ---

@router.get("/kb/articles")
def list_kb_articles(
    visibility: str | None = None,
    q: str | None = None,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.customers.models import KnowledgeArticle

    stmt = select(KnowledgeArticle).where(KnowledgeArticle.organization_id == tenant.organization_id)
    if visibility:
        stmt = stmt.where(KnowledgeArticle.visibility == visibility)
    rows = db.scalars(stmt.order_by(KnowledgeArticle.updated_at.desc())).all()
    if q:
        ql = q.strip().lower()
        rows = [r for r in rows if ql in r.title.lower() or ql in r.content.lower() or ql in r.category.lower()]
    return [
        {
            "id": r.id,
            "title": r.title,
            "slug": r.slug,
            "category": r.category,
            "content": r.content,
            "visibility": r.visibility,
            "is_published": r.is_published,
            "view_count": r.view_count,
            "helpful_count": r.helpful_count,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]


@router.post("/kb/articles", status_code=status.HTTP_201_CREATED)
def create_kb_article(
    payload: dict,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    from uuid import uuid4
    from app.customers.models import KnowledgeArticle

    title = str(payload.get("title") or "").strip()
    content = str(payload.get("content") or "").strip()
    if not title or not content:
        raise HTTPException(status_code=400, detail="title and content are required.")
    slug = str(payload.get("slug") or f"{title.lower().replace(' ', '-')[:60]}-{uuid4().hex[:6]}")
    article = KnowledgeArticle(
        organization_id=tenant.organization_id,
        title=title,
        slug=slug,
        category=str(payload.get("category") or "general"),
        content=content,
        visibility=str(payload.get("visibility") or "public"),
        is_published=bool(payload.get("is_published", True)),
    )
    db.add(article)
    db.commit()
    db.refresh(article)
    return {
        "id": article.id,
        "title": article.title,
        "slug": article.slug,
        "category": article.category,
        "visibility": article.visibility,
        "is_published": article.is_published,
    }


@router.get("/kb/public/{org_slug}")
def public_help_centre(
    org_slug: str,
    q: str | None = None,
    db: Session = Depends(get_db),
):
    from app.customers.models import KnowledgeArticle
    from app.models import Organization

    org = db.scalar(select(Organization).where(Organization.slug == org_slug))
    if not org:
        raise HTTPException(status_code=404, detail="Help centre not found.")
    rows = db.scalars(
        select(KnowledgeArticle).where(
            KnowledgeArticle.organization_id == org.id,
            KnowledgeArticle.visibility == "public",
            KnowledgeArticle.is_published.is_(True),
        )
    ).all()
    if q:
        ql = q.strip().lower()
        rows = [r for r in rows if ql in r.title.lower() or ql in r.content.lower()]
    return {
        "organization": org.name,
        "articles": [
            {"id": r.id, "title": r.title, "slug": r.slug, "category": r.category, "content": r.content}
            for r in rows
        ],
    }


@router.post("/kb/ai-answer")
def ai_kb_grounded_answer(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Knowledge-grounded AI Support Agent. Cites tenant KB articles; never invents unsupported answers."""
    from app.customers.models import KnowledgeArticle

    question = str(payload.get("question") or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="question is required.")

    tokens = [w for w in question.lower().replace("?", "").split() if len(w) > 2]
    articles = db.scalars(
        select(KnowledgeArticle).where(
            KnowledgeArticle.organization_id == tenant.organization_id,
            KnowledgeArticle.is_published.is_(True),
        )
    ).all()

    scored = []
    for art in articles:
        haystack = f"{art.title} {art.category} {art.content}".lower()
        hits = sum(1 for tok in tokens if tok in haystack)
        if hits > 0:
            scored.append((hits, art))
    scored.sort(key=lambda item: item[0], reverse=True)
    matched = [item[1] for item in scored[:3]]

    created_ticket_id = None
    if not matched:
        if payload.get("auto_create_ticket"):
            t = service.create_ticket(
                db,
                tenant.organization_id,
                TicketCreate(
                    contact_email=str(payload.get("contact_email") or tenant.user.email),
                    subject=question[:160],
                    description=f"Auto-escalated from AI Support Agent (no KB match): {question}",
                    priority="medium",
                    category="support",
                ),
            )
            created_ticket_id = t.id
        return {
            "grounded": False,
            "answer": "No matching Knowledge Base article was found for this question. Escalate to a support ticket for human review.",
            "citations": [],
            "created_ticket_id": created_ticket_id,
        }

    top = matched[0]
    return {
        "grounded": True,
        "answer": f"Based on '{top.title}': {top.content[:500]}",
        "citations": [{"id": a.id, "title": a.title, "category": a.category} for a in matched],
        "created_ticket_id": None,
    }


@router.get("/incidents")
def list_incidents(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.customers.models import SupportIncident

    rows = db.scalars(
        select(SupportIncident)
        .where(SupportIncident.organization_id == tenant.organization_id)
        .order_by(SupportIncident.created_at.desc())
    ).all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "severity": r.severity,
            "status": r.status,
            "affected_customers_count": r.affected_customers_count,
            "summary": r.summary,
            "created_at": r.created_at,
            "resolved_at": r.resolved_at,
        }
        for r in rows
    ]


@router.post("/incidents", status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: dict,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    from app.customers.models import SupportIncident

    title = str(payload.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="title is required.")
    inc = SupportIncident(
        organization_id=tenant.organization_id,
        title=title,
        severity=str(payload.get("severity") or "sev2"),
        status=str(payload.get("status") or "investigating"),
        affected_customers_count=int(payload.get("affected_customers_count") or 0),
        summary=payload.get("summary"),
    )
    db.add(inc)
    db.commit()
    db.refresh(inc)
    return {
        "id": inc.id,
        "title": inc.title,
        "severity": inc.severity,
        "status": inc.status,
        "affected_customers_count": inc.affected_customers_count,
    }


@router.patch("/incidents/{incident_id}")
def update_incident(
    incident_id: str,
    payload: dict,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    from datetime import datetime, timezone
    from app.customers.models import SupportIncident

    inc = db.scalar(
        select(SupportIncident).where(
            SupportIncident.id == incident_id,
            SupportIncident.organization_id == tenant.organization_id,
        )
    )
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")
    if "status" in payload:
        inc.status = str(payload["status"])
        if inc.status == "resolved" and not inc.resolved_at:
            inc.resolved_at = datetime.now(timezone.utc)
    if "affected_customers_count" in payload:
        inc.affected_customers_count = int(payload["affected_customers_count"])
    if "summary" in payload:
        inc.summary = payload["summary"]
    db.commit()
    return {"id": inc.id, "status": inc.status, "resolved_at": inc.resolved_at}


@router.get("/feedback")
def list_product_feedback(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.customers.models import ProductFeedback

    rows = db.scalars(
        select(ProductFeedback)
        .where(ProductFeedback.organization_id == tenant.organization_id)
        .order_by(ProductFeedback.votes_count.desc(), ProductFeedback.created_at.desc())
    ).all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "description": r.description,
            "category": r.category,
            "status": r.status,
            "votes_count": r.votes_count,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
def create_product_feedback(
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.customers.models import ProductFeedback

    title = str(payload.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="title is required.")
    fb = ProductFeedback(
        organization_id=tenant.organization_id,
        lead_id=payload.get("lead_id"),
        title=title,
        description=payload.get("description"),
        category=str(payload.get("category") or "feature"),
        status=str(payload.get("status") or "under_review"),
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return {"id": fb.id, "title": fb.title, "votes_count": fb.votes_count, "status": fb.status}


@router.post("/feedback/{feedback_id}/vote")
def vote_product_feedback(
    feedback_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.customers.models import ProductFeedback

    fb = db.scalar(
        select(ProductFeedback).where(
            ProductFeedback.id == feedback_id,
            ProductFeedback.organization_id == tenant.organization_id,
        )
    )
    if not fb:
        raise HTTPException(status_code=404, detail="Feedback item not found.")
    fb.votes_count += 1
    db.commit()
    return {"id": fb.id, "votes_count": fb.votes_count}


@router.get("/sla-policies")
def list_sla_policies(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.customers.models import SupportSLAConfig

    rows = db.scalars(
        select(SupportSLAConfig).where(SupportSLAConfig.organization_id == tenant.organization_id)
    ).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "priority": r.priority,
            "first_response_minutes": r.first_response_minutes,
            "resolution_minutes": r.resolution_minutes,
            "business_hours_only": r.business_hours_only,
            "escalation_target_role": r.escalation_target_role,
        }
        for r in rows
    ]


@router.post("/sla-policies", status_code=status.HTTP_201_CREATED)
def create_sla_policy(
    payload: dict,
    tenant: TenantContext = Depends(require_role("manager")),
    db: Session = Depends(get_db),
):
    from app.customers.models import SupportSLAConfig

    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required.")
    sla = SupportSLAConfig(
        organization_id=tenant.organization_id,
        name=name,
        priority=str(payload.get("priority") or "high"),
        first_response_minutes=int(payload.get("first_response_minutes") or 60),
        resolution_minutes=int(payload.get("resolution_minutes") or 480),
        business_hours_only=bool(payload.get("business_hours_only", True)),
        escalation_target_role=str(payload.get("escalation_target_role") or "manager"),
    )
    db.add(sla)
    db.commit()
    db.refresh(sla)
    return {"id": sla.id, "name": sla.name, "priority": sla.priority}


@router.post("/tickets/{ticket_id}/escalate")
def escalate_ticket(
    ticket_id: str,
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    ticket = db.scalar(
        select(SupportTicket).where(
            SupportTicket.id == ticket_id,
            SupportTicket.organization_id == tenant.organization_id,
        )
    )
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    ticket.priority = "urgent"
    ticket.status = "pending"
    reason = str(payload.get("reason") or "Escalated to Tier-2 / Manager SLA queue")
    from app.customers.models import TicketMessage

    db.add(
        TicketMessage(
            ticket_id=ticket.id,
            sender_type="agent",
            sender_email=tenant.user.email,
            body=f"[ESCALATED] {reason}",
            is_internal=True,
        )
    )
    db.commit()
    return {"id": ticket.id, "priority": ticket.priority, "status": ticket.status, "escalated": True}


@router.get("/support/analytics")
def get_support_analytics(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Support analytics: FCR %, backlog, avg CSAT, avg NPS, SLA compliance %, and category breakdown."""
    from datetime import datetime, timezone
    from app.customers.models import CustomerHealthRecord

    tickets = db.scalars(
        select(SupportTicket).where(SupportTicket.organization_id == tenant.organization_id)
    ).all()
    health_rows = db.scalars(
        select(CustomerHealthRecord).where(CustomerHealthRecord.organization_id == tenant.organization_id)
    ).all()

    total = len(tickets)
    resolved = [t for t in tickets if t.status in ("resolved", "closed")]
    backlog = [t for t in tickets if t.status in ("open", "pending", "in_progress")]
    csat_scores = [t.csat_score for t in tickets if t.csat_score is not None]
    nps_scores = [h.nps_score for h in health_rows if h.nps_score is not None]

    now_dt = datetime.now(timezone.utc)
    sla_breached = 0
    for t in backlog:
        if t.sla_due_at:
            due = t.sla_due_at if t.sla_due_at.tzinfo else t.sla_due_at.replace(tzinfo=timezone.utc)
            if due < now_dt:
                sla_breached += 1

    fcr_count = sum(1 for t in resolved if len(t.messages or []) <= 2)
    return {
        "total_tickets": total,
        "backlog_count": len(backlog),
        "resolved_count": len(resolved),
        "fcr_rate_pct": round((fcr_count / len(resolved)) * 100.0, 2) if resolved else 0.0,
        "avg_csat": round(sum(csat_scores) / len(csat_scores), 2) if csat_scores else None,
        "avg_nps": round(sum(nps_scores) / len(nps_scores), 2) if nps_scores else None,
        "sla_breached_count": sla_breached,
        "sla_compliance_pct": round(((total - sla_breached) / total) * 100.0, 2) if total else 100.0,
    }


