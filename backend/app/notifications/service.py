"""Notification aggregation service.

Read-model design: notifications are computed on demand from the domain tables
that already track "things needing attention" — no duplicated notification
store, no fan-out writes. Each category is a small indexed query capped at
``PER_SOURCE_LIMIT`` rows; results are merged and cursor-paginated.

Read state is per (user, organization, category) via ``UserNotificationCursor``.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.conversations.models import Conversation
from app.crm.models import CrmTask  # type: ignore[attr-defined]
from app.meetings.models import Meeting
from app.models import Lead
from app.notifications.models import UserNotificationCursor, now
from app.projects.models import Project, ProjectMilestone, ProjectTask
from app.signals.models import AccountSignal

logger = logging.getLogger(__name__)

PER_SOURCE_LIMIT = 50
MEETING_WINDOW_HOURS = 24
PROJECT_MILESTONE_DAYS = 7


def _severity_for_task(priority: str, due_at: Optional[datetime], status: str) -> str:
    if status == "open" and due_at and due_at < now():
        return "high"
    if priority == "high":
        return "high"
    if priority == "medium":
        return "normal"
    return "low"


def _collect_signals(session: Session, org_id: str, user_key: str) -> list[dict]:
    rows = session.execute(
        select(AccountSignal, Lead.company_name)
        .join(Lead, Lead.id == AccountSignal.lead_id, isouter=True)
        .where(
            AccountSignal.organization_id == org_id,
            AccountSignal.status == "new",
        )
        .order_by(AccountSignal.detected_at.desc())
        .limit(PER_SOURCE_LIMIT)
    ).all()
    items = []
    for signal, company in rows:
        confidence = signal.confidence_score or 0.0
        items.append(
            {
                "id": f"signals:{signal.id}",
                "category": "signals",
                "severity": "high" if confidence >= 0.75 else "normal",
                "title": signal.title,
                "body": f"{company or 'Account'} — {signal.signal_type.replace('_', ' ')}",
                "link": "/signals",
                "entity_type": "account_signal",
                "entity_id": signal.id,
                "created_at": signal.detected_at,
            }
        )
    return items


def _collect_messages(session: Session, org_id: str, user_key: str) -> list[dict]:
    rows = session.scalars(
        select(Conversation)
        .where(
            Conversation.organization_id == org_id,
            Conversation.unread_count > 0,
            Conversation.status == "open",
        )
        .order_by(Conversation.last_message_at.desc())
        .limit(PER_SOURCE_LIMIT)
    ).all()
    items = []
    for conv in rows:
        who = conv.subject or f"{conv.channel} conversation"
        items.append(
            {
                "id": f"messages:{conv.id}",
                "category": "messages",
                "severity": "high" if conv.priority in ("high", "urgent") else "normal",
                "title": f"{conv.unread_count} unread — {who}",
                "body": f"New {conv.channel} message awaiting reply",
                "link": "/omnichannel",
                "entity_type": "conversation",
                "entity_id": conv.id,
                "created_at": conv.last_message_at,
            }
        )
    return items


def _collect_tasks(session: Session, org_id: str, user_key: str) -> list[dict]:
    rows = session.scalars(
        select(CrmTask)
        .where(
            CrmTask.organization_id == org_id,
            CrmTask.status == "open",
            CrmTask.owner_id == user_key,
        )
        .order_by(CrmTask.due_at.asc().nullslast(), CrmTask.created_at.desc())
        .limit(PER_SOURCE_LIMIT)
    ).all()
    items = []
    for task in rows:
        due = task.due_at
        overdue = bool(due and due < now())
        items.append(
            {
                "id": f"tasks:{task.id}",
                "category": "tasks",
                "severity": _severity_for_task(task.priority, due, task.status),
                "title": task.title,
                "body": (
                    "Task overdue"
                    if overdue
                    else (f"Due {due.strftime('%d %b %H:%M')} UTC" if due else "Open task assigned to you")
                ),
                "link": "/followups",
                "entity_type": "crm_task",
                "entity_id": task.id,
                "created_at": task.created_at,
            }
        )
    return items


def _collect_project_tasks(session: Session, org_id: str, user_key: str) -> list[dict]:
    horizon = now() + timedelta(days=PROJECT_MILESTONE_DAYS)
    task_rows = session.execute(
        select(ProjectTask, Project.name)
        .join(Project, Project.id == ProjectTask.project_id)
        .where(
            Project.organization_id == org_id,
            ProjectTask.assigned_to_id == user_key,
            ProjectTask.status != "done",
        )
        .order_by(ProjectTask.due_date.asc().nullslast())
        .limit(PER_SOURCE_LIMIT)
    ).all()
    items = []
    for pt, project_name in task_rows:
        items.append(
            {
                "id": f"projects:task:{pt.id}",
                "category": "projects",
                "severity": "high" if pt.priority == "high" else "normal",
                "title": pt.title,
                "body": f"{project_name} — project task ({pt.status.replace('_', ' ')})",
                "link": "/projects",
                "entity_type": "project_task",
                "entity_id": pt.id,
                "created_at": pt.created_at,
            }
        )

    milestone_rows = session.execute(
        select(ProjectMilestone, Project.name)
        .join(Project, Project.id == ProjectMilestone.project_id)
        .where(
            Project.organization_id == org_id,
            Project.status.in_(("planning", "active")),
            ProjectMilestone.status != "achieved",
            ProjectMilestone.due_date.isnot(None),
        )
        .order_by(ProjectMilestone.due_date.asc())
        .limit(PER_SOURCE_LIMIT)
    ).all()
    today = now().date()
    for ms, project_name in milestone_rows:
        if ms.due_date is None or ms.due_date > horizon.date():
            continue
        overdue = ms.due_date < today
        items.append(
            {
                "id": f"projects:milestone:{ms.id}",
                "category": "projects",
                "severity": "high" if overdue else "normal",
                "title": ms.title,
                "body": (
                    f"{project_name} — milestone {'overdue' if overdue else 'due soon'} ({ms.due_date.isoformat()})"
                ),
                "link": "/projects",
                "entity_type": "project_milestone",
                "entity_id": ms.id,
                "created_at": ms.created_at,
            }
        )
    return items


def _collect_meetings(session: Session, org_id: str, user_key: str) -> list[dict]:
    horizon = now() + timedelta(hours=MEETING_WINDOW_HOURS)
    rows = session.scalars(
        select(Meeting)
        .where(
            Meeting.organization_id == org_id,
            Meeting.status == "scheduled",
            Meeting.scheduled_start.isnot(None),
            Meeting.scheduled_start <= horizon,
            Meeting.scheduled_start >= now() - timedelta(hours=1),
        )
        .order_by(Meeting.scheduled_start.asc())
        .limit(PER_SOURCE_LIMIT)
    ).all()
    items = []
    for m in rows:
        starts = m.scheduled_start
        items.append(
            {
                "id": f"meetings:{m.id}",
                "category": "meetings",
                "severity": "normal",
                "title": m.title,
                "body": f"Meeting {starts.strftime('%d %b %H:%M')} UTC — join link ready",
                "link": "/meetings",
                "entity_type": "meeting",
                "entity_id": m.id,
                "created_at": m.created_at,
            }
        )
    return items


# Registry — add new sources here; everything downstream is generic.
CATEGORY_COLLECTORS: dict[str, Callable[[Session, str, str], list[dict]]] = {
    "signals": _collect_signals,
    "messages": _collect_messages,
    "tasks": _collect_tasks,
    "projects": _collect_project_tasks,
    "meetings": _collect_meetings,
}

CATEGORY_META = {
    "signals": {"label": "New findings", "icon": "spark"},
    "messages": {"label": "Messages", "icon": "chat"},
    "tasks": {"label": "My tasks", "icon": "clipboard"},
    "projects": {"label": "Projects", "icon": "briefcase"},
    "meetings": {"label": "Meetings", "icon": "calendar"},
}


def _user_key(tenant_user_id: Optional[str]) -> str:
    return tenant_user_id or "org"


def _get_cursors(session: Session, org_id: str, user_key: str) -> dict[str, datetime]:
    rows = session.scalars(
        select(UserNotificationCursor).where(
            UserNotificationCursor.organization_id == org_id,
            UserNotificationCursor.user_id == user_key,
        )
    ).all()
    return {c.category: c.last_seen_at for c in rows}


def _count_unread(
    session: Session, org_id: str, user_key: str, cursors: dict[str, datetime]
) -> dict[str, int]:
    """Unread counts per category using cheap COUNT queries against cursors."""
    counts: dict[str, int] = {}

    sig_cursor = cursors.get("signals")
    q = select(func.count(AccountSignal.id)).where(
        AccountSignal.organization_id == org_id,
        AccountSignal.status == "new",
    )
    if sig_cursor:
        q = q.where(AccountSignal.detected_at > sig_cursor)
    counts["signals"] = int(session.scalar(q) or 0)

    msg_cursor = cursors.get("messages")
    q = select(func.count(Conversation.id)).where(
        Conversation.organization_id == org_id,
        Conversation.unread_count > 0,
        Conversation.status == "open",
    )
    if msg_cursor:
        q = q.where(Conversation.last_message_at > msg_cursor)
    counts["messages"] = int(session.scalar(q) or 0)

    task_cursor = cursors.get("tasks")
    q = select(func.count(CrmTask.id)).where(
        CrmTask.organization_id == org_id,
        CrmTask.status == "open",
        CrmTask.owner_id == user_key,
    )
    if task_cursor:
        q = q.where(CrmTask.created_at > task_cursor)
    counts["tasks"] = int(session.scalar(q) or 0)

    proj_cursor = cursors.get("projects")
    q = (
        select(func.count(ProjectTask.id))
        .join(Project, Project.id == ProjectTask.project_id)
        .where(
            Project.organization_id == org_id,
            ProjectTask.assigned_to_id == user_key,
            ProjectTask.status != "done",
        )
    )
    if proj_cursor:
        q = q.where(ProjectTask.created_at > proj_cursor)
    counts["projects"] = int(session.scalar(q) or 0)

    meet_cursor = cursors.get("meetings")
    horizon = now() + timedelta(hours=MEETING_WINDOW_HOURS)
    q = select(func.count(Meeting.id)).where(
        Meeting.organization_id == org_id,
        Meeting.status == "scheduled",
        Meeting.scheduled_start.isnot(None),
        Meeting.scheduled_start <= horizon,
        Meeting.scheduled_start >= now() - timedelta(hours=1),
    )
    if meet_cursor:
        q = q.where(Meeting.created_at > meet_cursor)
    counts["meetings"] = int(session.scalar(q) or 0)

    return counts


def get_summary(session: Session, org_id: str, user_id: Optional[str]) -> dict:
    key = _user_key(user_id)
    cursors = _get_cursors(session, org_id, key)
    counts = _count_unread(session, org_id, key, cursors)
    return {
        "total_unread": sum(counts.values()),
        "by_category": counts,
        "categories": CATEGORY_META,
        "generated_at": now().isoformat(),
    }


def list_notifications(
    session: Session,
    org_id: str,
    user_id: Optional[str],
    category: Optional[str] = None,
    unread_only: bool = False,
    limit: int = 30,
    before: Optional[datetime] = None,
) -> dict:
    key = _user_key(user_id)
    cursors = _get_cursors(session, org_id, key)

    categories = [category] if category in CATEGORY_COLLECTORS else list(CATEGORY_COLLECTORS)
    items: list[dict] = []
    for cat in categories:
        collector = CATEGORY_COLLECTORS[cat]
        try:
            items.extend(collector(session, org_id, key))
        except Exception as exc:  # one bad source must not break the whole feed
            logger.warning("notification collector %s failed: %s", cat, exc)

    # Merge-sort newest first, then apply cursor pagination on (created_at, id).
    items.sort(key=lambda i: (i["created_at"], i["id"]), reverse=True)

    if unread_only:
        items = [i for i in items if i["created_at"] > cursors.get(i["category"], datetime.min.replace(tzinfo=timezone.utc))]

    if before:
        items = [i for i in items if i["created_at"] < before]

    page = items[: max(1, min(limit, 100))]
    next_before = page[-1]["created_at"].isoformat() if len(items) > len(page) and page else None

    unread_ids = {
        i["id"]
        for i in items
        if i["created_at"] > cursors.get(i["category"], datetime.min.replace(tzinfo=timezone.utc))
    }
    for item in page:
        item["unread"] = item["id"] in unread_ids
        if isinstance(item["created_at"], datetime):
            item["created_at"] = item["created_at"].isoformat()

    return {
        "items": page,
        "next_before": next_before,
        "unread_only": unread_only,
        "generated_at": now().isoformat(),
    }


def mark_read(
    session: Session,
    org_id: str,
    user_id: Optional[str],
    categories: Optional[list[str]] = None,
    upto: Optional[datetime] = None,
) -> dict:
    key = _user_key(user_id)
    seen_at = upto or now()
    targets = [c for c in (categories or list(CATEGORY_COLLECTORS)) if c in CATEGORY_COLLECTORS]

    existing = {
        c.category: c
        for c in session.scalars(
            select(UserNotificationCursor).where(
                UserNotificationCursor.organization_id == org_id,
                UserNotificationCursor.user_id == key,
            )
        ).all()
    }
    updated = 0
    for cat in targets:
        cursor = existing.get(cat)
        if cursor is None:
            cursor = UserNotificationCursor(
                user_id=key, organization_id=org_id, category=cat, last_seen_at=seen_at
            )
            session.add(cursor)
        elif seen_at > cursor.last_seen_at:
            cursor.last_seen_at = seen_at
        updated += 1
    session.commit()
    return {"marked": updated, "categories": targets, "last_seen_at": seen_at.isoformat()}
