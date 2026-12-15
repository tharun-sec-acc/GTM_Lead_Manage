"""Real, tenant-scoped actions that configured AI agents may execute."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.crm.models import Activity, CrmTask, Opportunity
from app.models import Lead

ALLOWED_LIFECYCLE = {"lead", "mql", "sql", "opportunity", "customer", "churned"}
ALLOWED_QUALIFICATION = {"unqualified", "qualified", "disqualified"}
ACTIVITY_TYPES = {"note", "call", "email", "meeting", "task", "system"}


def _require_lead(session: Session, org_id: str, lead_id: str | None) -> Lead:
    if not lead_id:
        raise ValueError("'lead_id' is required.")
    lead = session.get(Lead, str(lead_id))
    if not lead or lead.organization_id != org_id:
        raise ValueError("Lead not found in this workspace.")
    return lead


def action_analyze_pipeline(session: Session, org_id: str, actor_id: str | None, params: dict) -> dict:
    leads = session.scalar(
        select(func.count(Lead.id)).where(Lead.organization_id == org_id)
    ) or 0
    opportunities = list(
        session.scalars(
            select(Opportunity).where(Opportunity.organization_id == org_id)
        ).all()
    )
    open_tasks = session.scalar(
        select(func.count(CrmTask.id)).where(
            CrmTask.organization_id == org_id, CrmTask.status == "open"
        )
    ) or 0
    return {
        "leads": int(leads),
        "opportunities": len(opportunities),
        "open_opportunities": sum(1 for o in opportunities if o.status == "open"),
        "won_opportunities": sum(1 for o in opportunities if o.status == "won"),
        "open_pipeline_cents": sum(o.amount_cents for o in opportunities if o.status == "open"),
        "won_value_cents": sum(o.amount_cents for o in opportunities if o.status == "won"),
        "open_tasks": int(open_tasks),
    }


def action_create_task(session: Session, org_id: str, actor_id: str | None, params: dict) -> dict:
    title = str(params.get("title") or "").strip()
    if not title:
        raise ValueError("'title' is required for create_task.")
    priority = str(params.get("priority") or "medium").lower()
    if priority not in {"low", "medium", "high"}:
        priority = "medium"
    lead_id = params.get("lead_id")
    if lead_id:
        _require_lead(session, org_id, lead_id)
    task = CrmTask(
        organization_id=org_id,
        title=title[:300],
        description=params.get("description"),
        priority=priority,
        status="open",
        lead_id=lead_id,
        owner_id=actor_id or params.get("owner_id"),
        created_by_id=actor_id,
    )
    session.add(task)
    session.flush()
    return {
        "task_id": task.id,
        "title": task.title,
        "status": task.status,
        "priority": task.priority,
        "lead_id": task.lead_id,
    }


def action_update_lead_stage(session: Session, org_id: str, actor_id: str | None, params: dict) -> dict:
    lead = _require_lead(session, org_id, params.get("lead_id"))
    changed: dict = {}
    stage = params.get("lifecycle_stage")
    if stage is not None:
        stage = str(stage).strip().lower()
        if stage not in ALLOWED_LIFECYCLE:
            raise ValueError(
                f"lifecycle_stage must be one of: {', '.join(sorted(ALLOWED_LIFECYCLE))}."
            )
        lead.lifecycle_stage = stage
        changed["lifecycle_stage"] = stage
    qualification = params.get("qualification_status")
    if qualification is not None:
        qualification = str(qualification).strip().lower()
        if qualification not in ALLOWED_QUALIFICATION:
            raise ValueError(
                f"qualification_status must be one of: {', '.join(sorted(ALLOWED_QUALIFICATION))}."
            )
        lead.qualification_status = qualification
        changed["qualification_status"] = qualification
    if not changed:
        raise ValueError("Provide lifecycle_stage or qualification_status.")
    session.flush()
    return {"lead_id": lead.id, "company_name": lead.company_name, **changed}


def action_score_lead(session: Session, org_id: str, actor_id: str | None, params: dict) -> dict:
    lead = _require_lead(session, org_id, params.get("lead_id"))
    from app.agents.service import compute_icp_score

    breakdown = compute_icp_score(session, org_id, lead.id)
    return {"lead_id": lead.id, **breakdown.model_dump()}


def action_log_activity(session: Session, org_id: str, actor_id: str | None, params: dict) -> dict:
    subject = str(params.get("subject") or "").strip()
    if not subject:
        raise ValueError("'subject' is required for log_activity.")
    activity_type = str(params.get("activity_type") or "note").lower()
    if activity_type not in ACTIVITY_TYPES:
        activity_type = "note"
    lead_id = params.get("lead_id")
    if lead_id:
        _require_lead(session, org_id, lead_id)
    activity = Activity(
        organization_id=org_id,
        lead_id=lead_id,
        activity_type=activity_type,
        subject=subject[:300],
        body=params.get("body"),
        owner_id=actor_id,
        activity_metadata={"source": "ai_agent"},
    )
    session.add(activity)
    session.flush()
    return {
        "activity_id": activity.id,
        "subject": activity.subject,
        "activity_type": activity.activity_type,
        "lead_id": activity.lead_id,
    }


def action_draft_followup(session: Session, org_id: str, actor_id: str | None, params: dict) -> dict:
    lead = _require_lead(session, org_id, params.get("lead_id"))
    greeting = f"Hi {(lead.designation or 'there').split()[0]}," if lead.designation else "Hello,"
    body_lines = [
        greeting,
        f"I am following up with {lead.company_name}"
        + (f" about {lead.industry}" if lead.industry else "")
        + ".",
        "Would a short call this week help us review the next steps?",
    ]
    if params.get("context"):
        body_lines.insert(2, str(params["context"])[:500])
    return {
        "lead_id": lead.id,
        "company_name": lead.company_name,
        "subject": f"Following up with {lead.company_name}"[:200],
        "body": "\n\n".join(body_lines),
        "sent": False,
        "note": "Draft only. Nothing was sent.",
    }


ACTIONS: dict[str, dict] = {
    "analyze_pipeline": {
        "key": "analyze_pipeline",
        "name": "Analyze pipeline",
        "description": "Read-only summary of leads, opportunities, pipeline value and open tasks.",
        "min_role": "rep",
        "parameters": [],
        "target_entity_type": "workspace",
        "handler": action_analyze_pipeline,
    },
    "create_task": {
        "key": "create_task",
        "name": "Create task",
        "description": "Create a CRM task in the workspace.",
        "min_role": "rep",
        "parameters": ["title (required)", "description", "priority", "lead_id"],
        "target_entity_type": "task",
        "handler": action_create_task,
    },
    "update_lead_stage": {
        "key": "update_lead_stage",
        "name": "Update lead stage",
        "description": "Update a lead's lifecycle stage or qualification status.",
        "min_role": "rep",
        "parameters": ["lead_id (required)", "lifecycle_stage", "qualification_status"],
        "target_entity_type": "lead",
        "handler": action_update_lead_stage,
    },
    "score_lead": {
        "key": "score_lead",
        "name": "Score lead",
        "description": "Compute and store the explainable ICP score for a lead.",
        "min_role": "rep",
        "parameters": ["lead_id (required)"],
        "target_entity_type": "lead",
        "handler": action_score_lead,
    },
    "log_activity": {
        "key": "log_activity",
        "name": "Log activity",
        "description": "Record a note, call, email or meeting on the CRM timeline.",
        "min_role": "rep",
        "parameters": ["subject (required)", "body", "activity_type", "lead_id"],
        "target_entity_type": "activity",
        "handler": action_log_activity,
    },
    "draft_followup": {
        "key": "draft_followup",
        "name": "Draft follow-up",
        "description": "Create a follow-up email draft from lead data. Nothing is sent.",
        "min_role": "rep",
        "parameters": ["lead_id (required)", "context"],
        "target_entity_type": "lead",
        "handler": action_draft_followup,
    },
}


def public_action_catalog() -> list[dict]:
    return [
        {
            "key": spec["key"],
            "name": spec["name"],
            "description": spec["description"],
            "min_role": spec["min_role"],
            "parameters": spec["parameters"],
            "target_entity_type": spec["target_entity_type"],
        }
        for spec in ACTIONS.values()
    ]
