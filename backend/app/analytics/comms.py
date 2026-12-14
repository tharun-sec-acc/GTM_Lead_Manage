"""Communication analytics — aggregates over conversations, messages,
calls and tasks. All org-scoped; simulated calls are excluded from PSTN
business metrics but reported separately."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def communication_analytics(session: Session, org_id: str, *,
                             days: int = 30,
                             channel: str | None = None,
                             agent_id: str | None = None) -> dict:
    from app.conversations.models import Conversation, ConversationMessage
    from app.crm.models import CrmTask
    from app.telephony.models import CallRecord

    since = datetime.now(timezone.utc) - timedelta(days=days)

    # ---- conversations -------------------------------------------------
    cq = select(Conversation).where(
        Conversation.organization_id == org_id,
        Conversation.created_at >= since)
    if channel:
        cq = cq.where(Conversation.channel == channel)
    if agent_id:
        cq = cq.where(Conversation.assignee_id == agent_id)
    convs = session.scalars(cq).all()
    conv_ids = [c.id for c in convs]

    active = sum(1 for c in convs if c.status in ("open", "pending"))
    resolved = sum(1 for c in convs if c.status == "resolved")
    unread = sum(c.unread_count or 0 for c in convs)
    channel_dist: dict[str, int] = {}
    for c in convs:
        channel_dist[c.channel] = channel_dist.get(c.channel, 0) + 1

    # ---- messages ------------------------------------------------------
    mq = select(ConversationMessage).where(
        ConversationMessage.organization_id == org_id,
        ConversationMessage.created_at >= since)
    if conv_ids:
        mq = mq.where(ConversationMessage.conversation_id.in_(conv_ids))
    if agent_id:
        mq = mq.where(ConversationMessage.author_user_id == agent_id)
    msgs = session.scalars(mq).all()

    msg_in = [m for m in msgs if m.direction == "inbound"]
    msg_out = [m for m in msgs if m.direction == "outbound"]
    delivered = sum(1 for m in msgs if m.status in ("delivered", "read"))
    read = sum(1 for m in msgs if m.status == "read")
    failed = sum(1 for m in msgs if m.status in ("failed", "undelivered"))

    # First-response time: per conversation, first inbound → next outbound.
    fr_times = []
    by_conv: dict[str, list] = {}
    for m in sorted(msgs, key=lambda m: m.created_at or since):
        by_conv.setdefault(m.conversation_id, []).append(m)
    for cid, seq in by_conv.items():
        last_in = None
        for m in seq:
            if m.direction == "inbound":
                last_in = m.created_at
            elif m.direction == "outbound" and last_in:
                if m.created_at and m.created_at > last_in:
                    fr_times.append((m.created_at - last_in).total_seconds())
                last_in = None
    avg_first_response = (sum(fr_times) / len(fr_times)) if fr_times else None

    # ---- calls ---------------------------------------------------------
    callq = select(CallRecord).where(
        CallRecord.organization_id == org_id,
        CallRecord.created_at >= since)
    if channel == "voice":
        pass  # calls are always voice; channel filter already applied to convs
    if agent_id:
        callq = callq.where(CallRecord.caller_user_id == agent_id)
    calls = session.scalars(callq).all()
    real_calls = [c for c in calls if not c.simulated]
    sim_calls = [c for c in calls if c.simulated]

    answered = [c for c in real_calls
                if c.status in ("completed", "in_progress")
                and (c.answered_at or c.duration_seconds > 0)]
    missed = [c for c in real_calls
              if c.direction == "inbound"
              and c.status in ("missed", "no_answer", "busy", "failed")]
    failed_calls = [c for c in real_calls if c.status == "failed"]
    durations = [c.duration_seconds for c in answered if c.duration_seconds]
    total_talk = sum(durations)

    outcomes: dict[str, int] = {}
    providers: dict[str, int] = {}
    for c in real_calls:
        key = c.disposition_code or c.status
        outcomes[key] = outcomes.get(key, 0) + 1
        p = c.provider or "unknown"
        providers[p] = providers.get(p, 0) + 1

    # ---- tasks ---------------------------------------------------------
    tq = select(CrmTask).where(
        CrmTask.organization_id == org_id,
        CrmTask.created_at >= since)
    if agent_id:
        tq = tq.where(CrmTask.owner_id == agent_id)
    tasks = session.scalars(tq).all()
    open_tasks = sum(1 for t in tasks
                     if getattr(t, "status", "open") not in
                     ("completed", "done", "cancelled"))
    overdue = sum(1 for t in tasks
                  if getattr(t, "due_date", None)
                  and t.due_at < datetime.now(timezone.utc)
                  and getattr(t, "status", "open") not in
                  ("completed", "done", "cancelled"))

    # Conversations whose latest message is inbound = awaiting agent reply.
    unanswered_conv_ids = {
        cid for cid, seq in by_conv.items()
        if seq and seq[-1].direction == "inbound"}

    total_interactions = len(msgs) + len(real_calls)
    return {
        "period_days": days,
        "filters": {"channel": channel, "agent_id": agent_id},
        "overview": {
            "total_interactions": total_interactions,
            "messages": len(msgs),
            "calls": len(real_calls),
            "simulated_calls_excluded": len(sim_calls),
            "active_conversations": active,
            "unanswered_conversations": sum(
                1 for c in convs
                if c.status == "open"
                and unanswered_conv_ids is not None
                and c.id in unanswered_conv_ids),
            "unread_messages": unread,
            "resolved_conversations": resolved,
            "channel_distribution": channel_dist,
        },
        "messaging": {
            "inbound": len(msg_in),
            "outbound": len(msg_out),
            "delivery_rate": round(delivered / len(msgs), 4) if msgs else None,
            "read_rate": round(read / len(msgs), 4) if msgs else None,
            "failure_count": failed,
            "avg_first_response_seconds": (
                round(avg_first_response) if avg_first_response else None),
        },
        "voice": {
            "total_calls": len(real_calls),
            "answered": len(answered),
            "missed": len(missed),
            "failed": len(failed_calls),
            "answer_rate": round(len(answered) / len(real_calls), 4)
                if real_calls else None,
            "avg_answered_duration_seconds": (
                round(sum(durations) / len(durations)) if durations else None),
            "total_talk_seconds": total_talk,
            "outcomes": outcomes,
            "providers": providers,
        },
        "team": {
            "open_tasks": open_tasks,
            "overdue_tasks": overdue,
            "conversations_handled": len(convs),
            "calls_handled": len(real_calls),
        },
    }
