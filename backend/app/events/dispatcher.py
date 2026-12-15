"""Domain event dispatcher for reliable event processing.

This module provides a dispatcher for the domain event system that:
- Claims pending events using SKIP LOCKED for safe concurrent processing
- Delivers events to registered consumers
- Handles retries with exponential backoff
- Tracks consumer processing state for idempotency
"""

import logging
import random
from datetime import timedelta
from typing import Callable

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.events.domain_events import DomainEventDelivery, DomainEventConsumer, record_event_consumption
from app.events.models import now
from app.tenancy import bind_tenant

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 8
LEASE_DURATION_MINUTES = 5


def claim_events(session: Session, limit: int = 50) -> list[tuple[str, str]]:
    """Claim pending events for processing using SKIP LOCKED.
    
    Returns list of (event_id, lease) tuples.
    """
    current = now()
    
    # Find pending or expired leased events
    rows = session.scalars(
        select(DomainEventDelivery)
        .where(
            DomainEventDelivery.status.in_(("pending", "leased")),
            DomainEventDelivery.due_at <= current,
        )
        .order_by(DomainEventDelivery.due_at, DomainEventDelivery.event_id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    
    leases = []
    for row in rows:
        if row.attempts >= row.max_attempts:
            row.status = "dead"
            row.last_error = "Max attempts exceeded"
            continue
        
        row.attempts += 1
        row.status = "leased"
        row.lease = f"{row.event_id}:{row.attempts}:{now().timestamp()}"
        row.lease_expires_at = current + timedelta(minutes=LEASE_DURATION_MINUTES)
        row.due_at = current + timedelta(minutes=LEASE_DURATION_MINUTES)  # Lease expiration
        leases.append((row.event_id, row.lease))
    
    return leases


def mark_event_published(session: Session, event_id: str, lease: str) -> bool:
    """Mark an event as successfully published."""
    row = session.scalar(
        select(DomainEventDelivery).where(
            DomainEventDelivery.event_id == event_id,
            DomainEventDelivery.lease == lease,
            DomainEventDelivery.status == "leased",
        ).with_for_update()
    )
    
    if not row:
        return False
    
    row.status = "published"
    row.published_at = now()
    row.completed_at = now()
    row.lease = None
    row.lease_expires_at = None
    row.last_error = None
    
    return True


def mark_event_failed(session: Session, event_id: str, lease: str, error: Exception) -> bool:
    """Mark an event as failed and schedule retry."""
    row = session.scalar(
        select(DomainEventDelivery).where(
            DomainEventDelivery.event_id == event_id,
            DomainEventDelivery.lease == lease,
            DomainEventDelivery.status == "leased",
        ).with_for_update()
    )
    
    if not row:
        return False
    
    row.status = "pending" if row.attempts < row.max_attempts else "dead"
    row.last_error = f"{type(error).__name__}: {str(error)[:200]}"
    row.lease = None
    row.lease_expires_at = None
    
    # Exponential backoff with jitter
    if row.attempts < row.max_attempts:
        backoff_seconds = min(2 ** row.attempts + random.uniform(0, 3), 300)  # Max 5 minutes
        row.due_at = now() + timedelta(seconds=backoff_seconds)
    
    return True


def get_event_for_processing(session: Session, event_id: str, lease: str) -> DomainEventDelivery | None:
    """Get an event for processing if the lease is valid."""
    return session.scalar(
        select(DomainEventDelivery).where(
            DomainEventDelivery.event_id == event_id,
            DomainEventDelivery.lease == lease,
            DomainEventDelivery.status == "leased",
        )
    )


def process_event(
    session: Session,
    event: DomainEventDelivery,
    consumer_name: str,
    handler: Callable[[Session, DomainEventDelivery], None],
) -> bool:
    """Process a single event with a specific consumer.
    
    This function handles idempotency by checking if the consumer has already
    processed this event.
    """
    # Check if already processed (idempotency)
    existing = session.scalar(
        select(DomainEventConsumer).where(
            DomainEventConsumer.event_id == event.event_id,
            DomainEventConsumer.consumer_name == consumer_name,
        )
    )
    
    if existing and existing.status == "processed":
        logger.debug(f"Event {event.event_id} already processed by {consumer_name}")
        return True
    
    try:
        # Bind tenant context
        bind_tenant(session, event.organization_id)
        
        # Execute the handler
        handler(session, event)
        
        # Record successful processing
        record_event_consumption(
            session=session,
            event_id=event.event_id,
            consumer_name=consumer_name,
            organization_id=event.organization_id,
            status="processed",
        )
        
        return True
        
    except Exception as e:
        # Record failed processing
        record_event_consumption(
            session=session,
            event_id=event.event_id,
            consumer_name=consumer_name,
            organization_id=event.organization_id,
            status="failed",
            error_message=str(e)[:500],
        )
        raise


def dispatch_pending_events(
    consumer_name: str,
    handler: Callable[[Session, DomainEventDelivery], None],
    limit: int = 50,
) -> int:
    """Dispatch pending events to a consumer.
    
    This is the main entry point for processing domain events. It:
    1. Claims pending events
    2. Processes each event with the handler
    3. Marks events as published or failed
    
    Returns the number of events processed.
    """
    processed_count = 0
    
    with SessionLocal.begin() as session:
        leases = claim_events(session, limit)
    
    for event_id, lease in leases:
        try:
            with SessionLocal.begin() as session:
                event = get_event_for_processing(session, event_id, lease)
                if not event:
                    continue
                
                # Process the event
                success = process_event(session, event, consumer_name, handler)
                
                if success:
                    # Mark as published if all consumers are done
                    # For now, we'll mark as published immediately
                    # In a more sophisticated system, we'd track all consumers
                    mark_event_published(session, event_id, lease)
                    processed_count += 1
                    
        except Exception as e:
            logger.error(f"Failed to process event {event_id}: {e}")
            with SessionLocal.begin() as session:
                mark_event_failed(session, event_id, lease, e)
    
    return processed_count


def get_event_backlog(session: Session) -> dict:
    """Get backlog statistics for domain events."""
    from sqlalchemy import func
    
    counts = {"pending": 0, "leased": 0, "published": 0, "dead": 0}
    overdue = 0
    
    for status, count in session.execute(
        select(DomainEventDelivery.status, func.count())
        .where(DomainEventDelivery.status.in_(tuple(counts.keys())))
        .group_by(DomainEventDelivery.status)
    ):
        counts[status] = count
    
    # Calculate overdue events
    result = session.execute(
        select(func.min(DomainEventDelivery.due_at))
        .where(
            DomainEventDelivery.status.in_(("pending", "leased")),
            DomainEventDelivery.due_at <= now(),
        )
    ).scalar()
    
    if result:
        overdue = (now() - result).total_seconds()
    
    return {"counts": counts, "overdue_seconds": overdue}
