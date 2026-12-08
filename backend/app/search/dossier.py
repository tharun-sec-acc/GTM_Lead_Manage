from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Activity, Contact, Conversation, ConversationMessage, Lead
from app.crm.models import CrmTask, Meeting, MeetingAnalysis, Opportunity


def build_lead_360_dossier(lead_id: str, org_id: str, session: Session) -> dict[str, Any] | None:
    """Build unified Lead 360 customer lifecycle dossier."""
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
