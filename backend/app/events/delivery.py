"""At-least-once broker delivery with a fenced, transactional local consumer."""
from datetime import timedelta
import logging
import random

from sqlalchemy import select

from app.database import SessionLocal
from app.events.models import CustomerEvent, WorkflowDelivery, new_id, now
from app.tenancy import bind_tenant

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 8


def claim(session, limit=50):
    current = now()
    rows = session.scalars(select(WorkflowDelivery).where(
        WorkflowDelivery.status.in_(("pending", "leased")),
        WorkflowDelivery.due_at <= current,
    ).order_by(WorkflowDelivery.due_at, WorkflowDelivery.event_id)
        .limit(limit).with_for_update(skip_locked=True))
    leases = []
    for row in rows:
        if row.attempts >= MAX_ATTEMPTS:
            row.status, row.lease, row.last_error = "dead", None, "LeaseExpired"
            continue
        row.attempts += 1
        row.status, row.lease = "leased", new_id()
        row.due_at = current + timedelta(minutes=5)
        leases.append((row.event_id, row.lease))
    return leases


def _locked(session, event_id, lease):
    return session.scalar(select(WorkflowDelivery).where(
        WorkflowDelivery.event_id == event_id, WorkflowDelivery.status == "leased",
        WorkflowDelivery.lease == lease,
    ).with_for_update())


def failed(event_id, lease, error):
    with SessionLocal.begin() as session:
        row = _locked(session, event_id, lease)
        if row:
            row.status = "dead" if row.attempts >= MAX_ATTEMPTS else "pending"
            row.last_error = type(error).__name__[:120]
            row.lease = None
            row.due_at = now() + timedelta(seconds=2 ** row.attempts + random.uniform(0, 3))
            logger.warning("Workflow delivery %s outcome=%s error=%s", event_id, row.status, row.last_error)


def publish(send):
    with SessionLocal.begin() as session:
        leases = claim(session)
    for event_id, lease in leases:
        try:
            send(event_id, lease)
        except Exception as error:
            failed(event_id, lease, error)
    return len(leases)


def consume(event_id, lease):
    from app.automation.service import enroll_customer_event

    try:
        with SessionLocal.begin() as session:
            row = _locked(session, event_id, lease)
            if not row:
                return False
            bind_tenant(session, row.organization_id)
            event = session.scalar(select(CustomerEvent).where(
                CustomerEvent.id == event_id, CustomerEvent.organization_id == row.organization_id,
            ))
            if event is None or row.version != 1:
                raise ValueError("Invalid event envelope")
            enroll_customer_event(session, event)
            # This row is also the receipt. Commit it together with the executions.
            row.status, row.completed_at = "done", now()
            row.last_error = row.lease = None
        return True
    except Exception as error:
        failed(event_id, lease, error)
        raise


def backlog(session):
    from datetime import timezone
    from sqlalchemy import func

    counts = {"pending": 0, "leased": 0, "dead": 0}
    overdue = 0
    for status, count, due in session.execute(select(
        WorkflowDelivery.status, func.count(), func.min(WorkflowDelivery.due_at),
    ).where(WorkflowDelivery.status.in_(tuple(counts))).group_by(WorkflowDelivery.status)):
        counts[status] = count
        if status != "dead":
            if due.tzinfo is None:
                due = due.replace(tzinfo=timezone.utc)
            overdue = max(overdue, (now() - due).total_seconds())
    return counts, overdue
