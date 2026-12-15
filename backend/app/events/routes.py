import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.database import SessionLocal, get_db
from app.tenancy import bind_tenant
from app.events import service
from app.auth.models import AuditLog
from app.events.models import CustomerEvent, WorkflowDelivery, now
from app.events.schemas import (
    CustomerEventResponse,
    EventBatchIngest,
    EventIngest,
    EventStreamResponse,
    EventTypeMetric,
)

logger = logging.getLogger("gtmprospecting.events.routes")

router = APIRouter(prefix="/events", tags=["Customer Data Platform (Events)"])


@router.post("/track", response_model=CustomerEventResponse, status_code=status.HTTP_201_CREATED)
def track_event(
    payload: EventIngest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Ingest a single customer behavioral event into the event store."""
    event = service.record_event(db, ctx.org_id, payload)
    db.commit()
    db.refresh(event)
    return event


@router.post("/batch", response_model=list[CustomerEventResponse], status_code=status.HTTP_201_CREATED)
def track_event_batch(
    payload: EventBatchIngest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Batch ingest up to 100 customer behavioral events."""
    results = []
    for item in payload.events:
        evt = service.record_event(db, ctx.org_id, item)
        results.append(evt)
    db.commit()
    for evt in results:
        db.refresh(evt)
    return results


@router.get("", response_model=EventStreamResponse)
def get_event_stream(
    event_name: str | None = Query(None, description="Filter by event name"),
    lead_id: str | None = Query(None, description="Filter by lead ID"),
    actor_id: str | None = Query(None, description="Filter by actor ID / email"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Retrieve paginated stream of customer behavioral events for the event debugger."""
    events, total = service.query_events(
        db, ctx.org_id, event_name=event_name, lead_id=lead_id, actor_id=actor_id, limit=limit, offset=offset
    )
    return EventStreamResponse(
        events=events,
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/live")
async def live_event_stream(
    request: Request,
    after: str | None = Query(default=None,
        description="ISO timestamp cursor for reconnect recovery"),
    events: str | None = Query(default=None,
        description="Comma-separated event_name filter"),
    ctx: TenantContext = Depends(get_tenant_context),
):
    """Server-Sent Events tail of the durable customer_events log.

    Postgres remains the authoritative store â€” this is a read projection.
    Clients reconnect with ``after=<last event_time>`` to recover missed
    events; the frontend dedupes by event id.
    """
    org_id = ctx.org_id
    allowed = {e.strip() for e in events.split(",") if e.strip()} if events else None
    try:
        cursor = (datetime.fromisoformat(after.replace("Z", "+00:00"))
                  if after else datetime.now(timezone.utc) - timedelta(seconds=30))
    except ValueError:
        cursor = datetime.now(timezone.utc) - timedelta(seconds=30)
    if cursor.tzinfo is None:
        cursor = cursor.replace(tzinfo=timezone.utc)

    async def stream():
        nonlocal cursor
        seen: set[str] = set()
        # Prime with recent backlog so reconnects don't miss events.
        while True:
            if await request.is_disconnected():
                return
            try:
                with SessionLocal() as db:
                    bind_tenant(db, org_id)
                    rows = db.scalars(select(CustomerEvent).where(
                        CustomerEvent.organization_id == org_id,
                        CustomerEvent.event_time >= cursor - timedelta(seconds=2),
                    ).order_by(CustomerEvent.event_time.asc()).limit(200)).all()
                for ev in rows:
                    if ev.id in seen:
                        continue
                    seen.add(ev.id)
                    if allowed and ev.event_name not in allowed:
                        continue
                    if ev.event_time and ev.event_time > cursor:
                        cursor = ev.event_time
                    payload = {
                        "id": ev.id,
                        "event": ev.event_name,
                        "time": ev.event_time.isoformat() if ev.event_time else None,
                        "actor_id": ev.actor_id,
                        "lead_id": ev.lead_id,
                        "contact_id": ev.contact_id,
                        "source": ev.source,
                        "properties": ev.properties or {},
                    }
                    yield f"data: {json.dumps(payload)}\n\n"
                # Bound memory: keep only recent ids.
                if len(seen) > 2000:
                    seen = set(list(seen)[-1000:])
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("SSE poll failed for org %s", org_id[:8])
            await asyncio.sleep(1.0)

    return StreamingResponse(
        stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache",
                 "X-Accel-Buffering": "no",
                 "Connection": "keep-alive"})


@router.get("/types", response_model=list[EventTypeMetric])
def list_event_types(
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Get frequency breakdown and last seen timestamp for each distinct event type."""
    return service.get_event_type_metrics(db, ctx.org_id)


@router.post("/simulate", response_model=CustomerEventResponse, status_code=status.HTTP_201_CREATED)
def simulate_event(
    event_name: str = Query("demo_requested", description="Event name to simulate"),
    lead_id: str | None = Query(None, description="Optional lead to associate"),
    actor_email: str | None = Query("prospect@example.com", description="Actor email"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Simulate an incoming customer event for live testing of journey workflows and segmentation."""
    payload = EventIngest(
        event_name=event_name,
        actor_id=actor_email,
        lead_id=lead_id,
        source="simulator",
        properties={"simulated": True, "referrer": "https://example.com/demo"},
    )
    event = service.record_event(db, ctx.org_id, payload)
    db.commit()
    db.refresh(event)
    return event


@router.get("/customer-journey/{lead_id}")
def get_connected_customer_journey(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Connects all 11 RevOS lifecycle stages (Discover -> Learn) for a shared customer identity."""
    from sqlalchemy import select
    from app.commerce.models import Invoice, Quote
    from app.crm.models import Activity, Opportunity
    from app.customers.models import SupportTicket
    from app.deal_rooms.models import DealRoom
    from app.auth.models import AuditLog
from app.events.models import CustomerEvent, WorkflowDelivery, now
    from app.models import Lead
    from app.projects.models import Project
    from app.renewals.models import RenewalContract

    org_id = ctx.org_id
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.organization_id == org_id))
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")

    activities = db.scalars(select(Activity).where(Activity.organization_id == org_id, Activity.lead_id == lead_id)).all()
    opps = db.scalars(select(Opportunity).where(Opportunity.organization_id == org_id, Opportunity.lead_id == lead_id)).all()
    quotes = db.scalars(select(Quote).where(Quote.organization_id == org_id, Quote.lead_id == lead_id)).all()
    deal_rooms = db.scalars(select(DealRoom).where(DealRoom.organization_id == org_id, DealRoom.lead_id == lead_id)).all()
    invoices = db.scalars(
        select(Invoice).where(Invoice.organization_id == org_id, Invoice.customer_email == (lead.email or ""))
    ).all()
    projects = db.scalars(select(Project).where(Project.organization_id == org_id, Project.lead_id == lead_id)).all()
    tickets = db.scalars(select(SupportTicket).where(SupportTicket.organization_id == org_id, SupportTicket.lead_id == lead_id)).all()
    renewals = db.scalars(select(RenewalContract).where(RenewalContract.organization_id == org_id, RenewalContract.lead_id == lead_id)).all()
    events = db.scalars(select(CustomerEvent).where(CustomerEvent.organization_id == org_id, CustomerEvent.lead_id == lead_id)).all()

    stages = [
        {"stage": "1. Discover", "completed": True, "evidence_count": 1},
        {"stage": "2. Research", "completed": bool(lead.extra or getattr(lead, "research_summary", None)), "evidence_count": 1 if (lead.extra or getattr(lead, "research_summary", None)) else 0},
        {"stage": "3. Acquire", "completed": bool(lead.source), "evidence_count": 1 if lead.source else 0},
        {"stage": "4. Engage", "completed": len(activities) > 0, "evidence_count": len(activities)},
        {"stage": "5. Convert", "completed": len(opps) > 0, "evidence_count": len(opps)},
        {"stage": "6. Close", "completed": any(o.is_won for o in opps) or len(quotes) > 0 or len(deal_rooms) > 0, "evidence_count": len(quotes) + len(deal_rooms)},
        {"stage": "7. Collect", "completed": any(i.status == "paid" for i in invoices), "evidence_count": len(invoices)},
        {"stage": "8. Deliver", "completed": len(projects) > 0, "evidence_count": len(projects)},
        {"stage": "9. Support", "completed": len(tickets) > 0, "evidence_count": len(tickets)},
        {"stage": "10. Retain", "completed": len(renewals) > 0, "evidence_count": len(renewals)},
        {"stage": "11. Learn", "completed": len(events) > 0, "evidence_count": len(events)},
    ]
    completed_count = sum(1 for s in stages if s["completed"])
    return {
        "lead_id": lead.id,
        "company_name": lead.company_name,
        "lifecycle_stage": lead.lifecycle_stage,
        "connected_stages_completed": completed_count,
        "total_stages": len(stages),
        "stages": stages,
    }

@router.get("/deliveries")
def inspect_deliveries(
    state: str = Query("dead", pattern="^(pending|leased|dead|done)$"),
    limit: int = Query(50, ge=1, le=200),
    ctx: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(WorkflowDelivery).where(
        WorkflowDelivery.organization_id == ctx.org_id, WorkflowDelivery.status == state,
    ).order_by(WorkflowDelivery.due_at, WorkflowDelivery.event_id).limit(limit))
    return [dict(event_id=row.event_id, status=row.status, attempts=row.attempts,
                 due_at=row.due_at, last_error=row.last_error, completed_at=row.completed_at)
            for row in rows]


@router.post("/deliveries/{event_id}/replay")
def replay_delivery(
    event_id: str,
    ctx: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    if not ctx.user_id:
        raise HTTPException(401, "Sign in required.")
    row = db.scalar(select(WorkflowDelivery).where(
        WorkflowDelivery.organization_id == ctx.org_id, WorkflowDelivery.event_id == event_id,
    ).with_for_update())
    if not row:
        raise HTTPException(404, "Delivery not found.")
    if row.status != "dead":
        raise HTTPException(409, "Only dead letters can be replayed.")
    db.add(AuditLog(organization_id=ctx.org_id, user_id=ctx.user_id,
                    action="workflow_delivery_replay", resource_type="customer_event",
                    resource_id=event_id, details={"attempts": row.attempts, "error": row.last_error}))
    row.status, row.attempts, row.due_at = "pending", 0, now()
    row.lease = row.last_error = None
    db.commit()
    return {"event_id": event_id, "status": "pending"}
