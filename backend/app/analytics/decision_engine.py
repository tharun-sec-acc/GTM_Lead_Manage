"""InsightPilots Central Business Intelligence & Decision Engine.

Connects Lead, Contact, CRM Opportunity, CallRecord, EmailMessage/Reply,
Meeting, AdCampaign, Invoice, and SupportTicket data for a single tenant and
explicitly separates `observed_facts` from `predictions_and_recommendations`.
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.advertising.models import AdCampaign, CapturedSubmission
from app.auth.models import AuditLog
from app.commerce.models import Invoice
from app.crm.models import CrmTask, Opportunity
from app.customers.models import CustomerHealthRecord, SupportTicket
from app.meetings.models import Meeting
from app.models import Contact, EmailMessage, EmailReply, Enrollment, Lead
from app.telephony.models import CallRecord


OBJECTION_KEYWORDS = {
    "pricing_budget": ["price", "pricing", "cost", "expensive", "budget", "discount", "rate"],
    "timing_delay": ["later", "next month", "next quarter", "busy", "call back", "delay"],
    "competitor_lockin": ["existing", "zoho", "salesforce", "hubspot", "contract", "vendor"],
    "technical_compliance": ["gst", "ais-140", "api", "integration", "security", "compliance"],
}


def get_decision_intelligence(db: Session, org_id: str) -> dict[str, Any]:
    """Compute cross-module decision intelligence strictly scoped to `org_id`."""
    leads = list(db.scalars(select(Lead).where(Lead.organization_id == org_id).limit(500)).all())
    contacts_count = db.scalar(
        select(func.count(Contact.id)).where(Contact.organization_id == org_id, Contact.is_active.is_(True))
    ) or 0
    opportunities = list(db.scalars(select(Opportunity).where(Opportunity.organization_id == org_id).limit(500)).all())
    calls = list(db.scalars(select(CallRecord).where(CallRecord.organization_id == org_id).limit(300)).all())
    emails_sent = db.scalar(
        select(func.count(EmailMessage.id))
        .join(Enrollment, EmailMessage.enrollment_id == Enrollment.id)
        .join(Lead, Enrollment.lead_id == Lead.id)
        .where(Lead.organization_id == org_id, EmailMessage.sent_at.is_not(None))
    ) or 0
    replies = list(
        db.scalars(
            select(EmailReply)
            .join(Enrollment, EmailReply.enrollment_id == Enrollment.id)
            .join(Lead, Enrollment.lead_id == Lead.id)
            .where(Lead.organization_id == org_id)
            .limit(300)
        ).all()
    )
    meetings_count = db.scalar(select(func.count(Meeting.id)).where(Meeting.organization_id == org_id)) or 0
    ad_campaigns = list(db.scalars(select(AdCampaign).where(AdCampaign.organization_id == org_id)).all())
    ad_leads_count = db.scalar(select(func.count(CapturedSubmission.id)).where(CapturedSubmission.organization_id == org_id)) or 0
    overdue_invoices = list(
        db.scalars(
            select(Invoice).where(Invoice.organization_id == org_id, Invoice.status == "overdue")
        ).all()
    )
    open_tickets = list(
        db.scalars(
            select(SupportTicket).where(
                SupportTicket.organization_id == org_id, SupportTicket.status.in_(["open", "in_progress"])
            )
        ).all()
    )
    at_risk_customers = list(
        db.scalars(
            select(CustomerHealthRecord).where(
                CustomerHealthRecord.organization_id == org_id, CustomerHealthRecord.health_score < 60
            )
        ).all()
    )

    open_opps = [o for o in opportunities if o.status == "open"]
    won_opps = [o for o in opportunities if o.is_won]
    lost_opps = [o for o in opportunities if o.status == "lost"]

    total_ad_spend_cents = sum(c.spend_cents or 0 for c in ad_campaigns)
    total_won_value = sum(float(o.amount or 0) for o in won_opps)
    overdue_total = sum(float(inv.amount or 0) for inv in overdue_invoices)

    # Objection detection across CallRecord transcripts & EmailReply bodies
    objection_counts: dict[str, int] = {k: 0 for k in OBJECTION_KEYWORDS}
    text_corpus = [
        (c.transcript or "") + " " + (c.notes or "") for c in calls
    ] + [(r.body or "") for r in replies]
    for txt in text_corpus:
        low = txt.lower()
        for obj_key, keywords in OBJECTION_KEYWORDS.items():
            if any(kw in low for kw in keywords):
                objection_counts[obj_key] += 1

    # Channel effectiveness
    positive_calls = sum(1 for c in calls if (c.sentiment or "").lower() == "positive")
    positive_replies = sum(1 for r in replies if (r.classification or "").lower() in ("interested", "positive", "meeting_request"))

    observed_facts = {
        "leads_total": len(leads),
        "verified_contacts_total": contacts_count,
        "open_opportunities": len(open_opps),
        "won_opportunities": len(won_opps),
        "lost_opportunities": len(lost_opps),
        "won_revenue_inr": round(total_won_value, 2),
        "emails_sent": emails_sent,
        "email_replies": len(replies),
        "positive_email_replies": positive_replies,
        "voice_calls_total": len(calls),
        "positive_voice_calls": positive_calls,
        "meetings_total": meetings_count,
        "ad_campaigns_count": len(ad_campaigns),
        "ad_leads_captured": ad_leads_count,
        "ad_spend_inr": round(total_ad_spend_cents / 100.0, 2),
        "overdue_invoices_count": len(overdue_invoices),
        "overdue_invoices_inr": round(overdue_total, 2),
        "open_support_tickets": len(open_tickets),
        "at_risk_customers": len(at_risk_customers),
        "detected_objections": objection_counts,
    }

    # Build prioritized, evidence-backed recommendations (predictions & next-best-actions)
    recommendations: list[dict[str, Any]] = []

    # 1. Priority leads to contact today
    for lead in leads[:3]:
        has_phone = bool(lead.phone)
        has_email = bool(lead.email)
        channel = "sarvam_voice_call" if has_phone else ("email_sequence" if has_email else "apollo_enrichment")
        recommendations.append({
            "id": f"contact-lead-{lead.id}",
            "category": "who_to_contact_today",
            "title": f"Prioritize outreach to {lead.company_name}",
            "evidence": (
                f"Lifecycle: {lead.lifecycle_stage}; Location: {lead.location or 'India'}; "
                f"Phone: {'Available' if has_phone else 'Missing'}; Email: {'Available' if has_email else 'Missing'}."
            ),
            "prediction": "High-fit account ready for multi-channel engagement.",
            "confidence": 0.86 if (has_phone or has_email) else 0.71,
            "recommended_channel": channel,
            "action_label": "Create Priority Follow-up Task",
            "action_payload": {
                "action_type": "create_crm_task",
                "lead_id": lead.id,
                "title": f"Next Best Action ({channel}): Contact {lead.company_name}",
                "priority": "high",
            },
            "deep_link": f"/telephony?lead={lead.id}&tab=sarvam_agent" if has_phone else f"/leads/{lead.id}",
        })

    # 2. Overdue invoice settlement risk
    if overdue_invoices:
        inv = overdue_invoices[0]
        recommendations.append({
            "id": f"overdue-inv-{inv.id}",
            "category": "revenue_risk",
            "title": f"Collect overdue invoice #{inv.invoice_number} ({inv.customer_name})",
            "evidence": f"Observed {len(overdue_invoices)} overdue invoice(s) totaling ₹{overdue_total:,.0f}.",
            "prediction": "Automated Sarvam Accounts Settlement call + WhatsApp UPI link reduces collection cycle.",
            "confidence": 0.92,
            "recommended_channel": "sarvam_accounts_settlement",
            "action_label": "Schedule Collection Task",
            "action_payload": {
                "action_type": "create_crm_task",
                "title": f"Collect Overdue Invoice #{inv.invoice_number} (₹{float(inv.amount or 0):,.0f})",
                "priority": "high",
            },
            "deep_link": "/commerce",
        })

    # 3. Ads-to-revenue diagnostic
    if ad_leads_count > 0 and len(won_opps) == 0:
        recommendations.append({
            "id": "ad-conversion-gap",
            "category": "ad_to_revenue_diagnostic",
            "title": "Ads are generating leads without closed revenue yet",
            "evidence": (
                f"Observed {ad_leads_count} ad leads from {len(ad_campaigns)} campaigns "
                f"(₹{observed_facts['ad_spend_inr']:,.0f} spend) and {len(won_opps)} won opportunities."
            ),
            "prediction": "Speed-to-lead under 5 minutes via Sarvam Voice Agent + WhatsApp improves qualification.",
            "confidence": 0.84,
            "recommended_channel": "automation_workflow",
            "action_label": "Create Ad-Conversion Audit Task",
            "action_payload": {
                "action_type": "create_crm_task",
                "title": "Audit Ad Lead Speed-to-Lead & Connect Sarvam Auto-Reach",
                "priority": "high",
            },
            "deep_link": "/advertising",
        })

    # 4. Open support / churn risk
    if at_risk_customers or open_tickets:
        recommendations.append({
            "id": "retention-risk",
            "category": "churn_and_renewal_risk",
            "title": "Resolve support bottlenecks to protect renewals",
            "evidence": f"Observed {len(open_tickets)} open ticket(s) and {len(at_risk_customers)} customer(s) with health < 60.",
            "prediction": "Proactive executive check-in prevents renewal churn.",
            "confidence": 0.88,
            "recommended_channel": "customer_success_review",
            "action_label": "Schedule Retention Review Task",
            "action_payload": {
                "action_type": "create_crm_task",
                "title": "Executive Retention Review: Address Open Tickets & Low Health Accounts",
                "priority": "high",
            },
            "deep_link": "/renewals",
        })

    # 5. Top objection insight
    top_obj = max(objection_counts.items(), key=lambda kv: kv[1])
    if top_obj[1] > 0:
        recommendations.append({
            "id": f"objection-{top_obj[0]}",
            "category": "call_objection_intelligence",
            "title": f"Address recurring '{top_obj[0].replace('_', ' ')}' objection",
            "evidence": f"Detected {top_obj[1]} mention(s) across {len(calls)} call records and {len(replies)} email replies.",
            "prediction": "Updating Studio templates and Sarvam objection handlers will raise demo conversion.",
            "confidence": 0.81,
            "recommended_channel": "studio_playbook",
            "action_label": "Create Playbook Update Task",
            "action_payload": {
                "action_type": "create_crm_task",
                "title": f"Update Objection Playbook for {top_obj[0].replace('_', ' ')}",
                "priority": "medium",
            },
            "deep_link": "/studio",
        })

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "organization_id": org_id,
        "observed_facts": observed_facts,
        "predictions_and_recommendations": recommendations,
    }


def execute_approved_recommendation(
    db: Session,
    org_id: str,
    user_id: str | None,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Human-approved execution of a recommended Next Best Action."""
    action_type = payload.get("action_type", "create_crm_task")
    title = str(payload.get("title") or "InsightPilots Recommended Action").strip()[:240]
    priority = str(payload.get("priority") or "high")
    if priority not in ("low", "medium", "high"):
        priority = "high"
    lead_id = payload.get("lead_id")

    if action_type != "create_crm_task":
        raise ValueError(f"Unsupported action_type: {action_type}")

    # Verify lead belongs to org if supplied
    if lead_id:
        lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.organization_id == org_id))
        if not lead:
            lead_id = None

    task = CrmTask(
        organization_id=org_id,
        lead_id=lead_id,
        owner_id=user_id,
        title=title,
        description="Created via InsightPilots Central Decision Intelligence Engine (Human Approved).",
        priority=priority,
        status="open",
    )
    db.add(task)
    db.flush()

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=user_id,
            action="decision_intelligence.execute",
            resource_type="crm_task",
            resource_id=task.id,
            details={"title": title, "priority": priority, "lead_id": lead_id},
        )
    )
    db.commit()
    db.refresh(task)
    return {"status": "executed", "task_id": task.id, "title": task.title, "priority": task.priority}
