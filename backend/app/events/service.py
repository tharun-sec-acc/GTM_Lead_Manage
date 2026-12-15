import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.tenancy import bind_tenant
from app.events.models import CustomerEvent
from app.events.schemas import EventIngest, EventTypeMetric
from app.models import Campaign, Contact, Lead

logger = logging.getLogger("gtmprospecting.events")


def now() -> datetime:
    return datetime.now(timezone.utc)


def record_event(
    session: Session,
    org_id: str,
    payload: EventIngest,
) -> CustomerEvent:
    """Idempotently ingest and persist a customer behavioral event."""
    bind_tenant(session, org_id)
    # 1. Idempotency check
    if payload.idempotency_key:
        if session.get_bind().dialect.name == "postgresql":
            # Serialize requests for one tenant/key until the caller commits.
            session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                            {"key": f"{org_id}:{payload.idempotency_key}"})
        existing = session.scalar(
            select(CustomerEvent).where(
                CustomerEvent.organization_id == org_id,
                CustomerEvent.idempotency_key == payload.idempotency_key,
            )
        )
        if existing:
            return existing

    # 2. Resolve Lead / Contact if actor_id looks like an email
    lead_id = payload.lead_id
    contact_id = payload.contact_id

    if payload.actor_id and ("@" in payload.actor_id) and (not lead_id or not contact_id):
        clean_email = payload.actor_id.strip().lower()
        contact = session.scalar(
            select(Contact).where(
                Contact.organization_id == org_id,
                func.lower(Contact.email) == clean_email,
            ).limit(1)
        )
        if contact:
            contact_id = contact_id or contact.id
            lead_id = lead_id or contact.lead_id
        else:
            lead = session.scalar(
                select(Lead).where(
                    Lead.organization_id == org_id,
                    func.lower(Lead.email) == clean_email,
                ).limit(1)
            )
            if lead:
                lead_id = lead_id or lead.id

    # Explicit and inferred references must belong to the same workspace.
    from app.automation.models import AutomationWorkflow
    from fastapi import HTTPException

    for model, key in ((Lead, lead_id), (Contact, contact_id),
                       (Campaign, payload.campaign_id), (AutomationWorkflow, payload.workflow_id)):
        if key is not None and session.scalar(select(model.id).where(
            model.id == key, model.organization_id == org_id,
        )) is None:
            raise HTTPException(404, "Event resource not found.")

    # 3. Create event
    event = CustomerEvent(
        organization_id=org_id,
        event_name=payload.event_name.strip(),
        event_time=payload.event_time or now(),
        actor_type=payload.actor_type,
        actor_id=payload.actor_id,
        lead_id=lead_id,
        contact_id=contact_id,
        campaign_id=payload.campaign_id,
        workflow_id=payload.workflow_id,
        source=payload.source,
        properties=payload.properties or {},
        correlation_id=payload.correlation_id,
        idempotency_key=payload.idempotency_key,
    )
    session.add(event)
    session.flush()

    # Publish Redis notification for real-time SSE (async, non-blocking)
    try:
        import asyncio
        from app.events.sse import publish_event_notification
        
        # Schedule the notification to be sent after the transaction commits
        # This is a fire-and-forget operation
        event_data = {
            "id": event.id,
            "event_name": event.event_name,
            "event_time": event.event_time.isoformat() if event.event_time else None,
            "actor_id": event.actor_id,
            "lead_id": event.lead_id,
            "contact_id": event.contact_id,
            "source": event.source,
            "properties": event.properties or {},
        }
        
        # Use asyncio to schedule the publish (will be executed when event loop is available)
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.create_task(publish_event_notification(event.id, org_id, event_data))
        except RuntimeError:
            # No event loop running, skip notification (will be picked up by polling)
            pass
            
    except Exception as e:
        # Don't fail the event recording if notification fails
        logger.debug(f"Failed to schedule event notification: {e}")

    return event


def query_events(
    session: Session,
    org_id: str,
    event_name: str | None = None,
    lead_id: str | None = None,
    actor_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[CustomerEvent], int]:
    stmt = select(CustomerEvent).where(CustomerEvent.organization_id == org_id)

    if event_name:
        stmt = stmt.where(CustomerEvent.event_name == event_name)
    if lead_id:
        stmt = stmt.where(CustomerEvent.lead_id == lead_id)
    if actor_id:
        stmt = stmt.where(CustomerEvent.actor_id == actor_id)

    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    events = list(session.scalars(stmt.order_by(CustomerEvent.event_time.desc()).offset(offset).limit(limit)).all())
    return events, total


def get_event_type_metrics(session: Session, org_id: str) -> list[EventTypeMetric]:
    rows = session.execute(
        select(
            CustomerEvent.event_name,
            func.count(CustomerEvent.id).label("cnt"),
            func.max(CustomerEvent.event_time).label("last_seen"),
        )
        .where(CustomerEvent.organization_id == org_id)
        .group_by(CustomerEvent.event_name)
        .order_by(func.count(CustomerEvent.id).desc())
    ).all()

    return [
        EventTypeMetric(
            event_name=r[0],
            count=int(r[1]),
            last_seen_at=r[2],
        )
        for r in rows
    ]
