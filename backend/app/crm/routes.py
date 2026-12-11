import io
import json
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.auth.models import AuditLog, OrganizationMember, User, now
from app.crm import service
from app.crm.models import (
    Activity,
    CrmTask,
    CustomFieldDefinition,
    Opportunity,
    OpportunityStageEvent,
    Pipeline,
    PipelineStage,
    SavedView,
)
from app.crm.schemas import (
    ActivityCreate,
    CloseRequest,
    CustomFieldCreate,
    CustomFieldUpdate,
    LeadCrmUpdate,
    MergeRequest,
    OpportunityCreate,
    OpportunityUpdate,
    PipelineCreate,
    PipelineUpdate,
    SavedViewCreate,
    StageChangeRequest,
    StageCreate,
    StageUpdate,
    TaskCreate,
    TaskUpdate,
)
from app.crm.service import (
    VALID_ACTIVITY_TYPES,
    VALID_LIFECYCLE,
    VALID_QUALIFICATIONS,
)
from app.database import get_db
from app.models import Contact, Lead

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/crm", tags=["CRM"])


def _audit(
    session: Session,
    ctx: TenantContext,
    request: Request,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict | None = None,
) -> None:
    session.add(
        AuditLog(
            organization_id=ctx.org_id,
            user_id=ctx.user.id if ctx.user else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details or {},
            ip_address=request.client.host if request.client else None,
        )
    )


def _require_opportunity(
    session: Session, ctx: TenantContext, opportunity_id: str
) -> Opportunity:
    opportunity = session.get(Opportunity, opportunity_id)
    if not opportunity or opportunity.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Opportunity not found.")
    return opportunity


def _require_task(session: Session, ctx: TenantContext, task_id: str) -> CrmTask:
    task = session.get(CrmTask, task_id)
    if not task or task.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    return task


def _require_lead(
    session: Session, ctx: TenantContext, lead_id: str, claim: bool = False
) -> Lead:
    try:
        return service.resolve_lead(session, ctx.organization, lead_id, claim=claim)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


def _apply_values(instance, values: dict, required: set[str] | None = None) -> None:
    """Apply a partial update, ignoring explicit nulls for NOT NULL columns."""
    required = required or set()
    for key, value in values.items():
        if value is None and key in required:
            continue
        setattr(instance, key, value)


# ------------------------------- pipelines -------------------------------


@router.get("/pipelines")
def get_pipelines(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return [service.serialize_pipeline(session, item) for item in service.list_pipelines(session, ctx.organization)]


@router.post("/pipelines", status_code=201)
def create_pipeline(
    data: PipelineCreate,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    name = data.name.strip()
    existing = session.scalar(
        select(Pipeline).where(
            Pipeline.organization_id == ctx.org_id,
            func.lower(Pipeline.name) == name.lower(),
        )
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "A pipeline with that name already exists.")

    pipeline = Pipeline(
        organization_id=ctx.org_id,
        name=name,
        description=data.description,
        is_default=not session.scalar(
            select(func.count(Pipeline.id)).where(Pipeline.organization_id == ctx.org_id)
        ),
    )
    session.add(pipeline)
    session.flush()
    if data.stages:
        for idx, spec in enumerate(data.stages):
            session.add(
                PipelineStage(
                    pipeline_id=pipeline.id,
                    name=spec.name,
                    position=spec.position if spec.position is not None else idx,
                    probability=spec.probability,
                    is_won=spec.is_won,
                    is_lost=spec.is_lost,
                )
            )
    else:
        for spec in service.DEFAULT_STAGES:
            session.add(
                PipelineStage(
                    pipeline_id=pipeline.id,
                    name=spec["name"],
                    position=spec["position"],
                    probability=spec["probability"],
                    is_won=spec.get("is_won", False),
                    is_lost=spec.get("is_lost", False),
                )
            )
    session.commit()
    session.refresh(pipeline)
    return service.serialize_pipeline(session, pipeline)


@router.patch("/pipelines/{pipeline_id}")
def update_pipeline(
    pipeline_id: str,
    data: PipelineUpdate,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        pipeline = service.ownership_checked_pipeline(session, ctx.organization, pipeline_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    values = data.model_dump(exclude_unset=True)
    if "name" in values and values["name"]:
        values["name"] = values["name"].strip()
        clash = session.scalar(
            select(Pipeline).where(
                Pipeline.organization_id == ctx.org_id,
                func.lower(Pipeline.name) == values["name"].lower(),
                Pipeline.id != pipeline.id,
            )
        )
        if clash:
            raise HTTPException(status.HTTP_409_CONFLICT, "A pipeline with that name already exists.")
    _apply_values(pipeline, values, {"name", "is_default", "is_archived", "position"})
    session.commit()
    return service.serialize_pipeline(session, pipeline)


@router.post("/pipelines/{pipeline_id}/stages", status_code=201)
def create_stage(
    pipeline_id: str,
    data: StageCreate,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        pipeline = service.ownership_checked_pipeline(session, ctx.organization, pipeline_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    if data.is_won and data.is_lost:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A stage cannot be both won and lost.")

    clash = session.scalar(
        select(PipelineStage).where(
            PipelineStage.pipeline_id == pipeline.id,
            func.lower(PipelineStage.name) == data.name.strip().lower(),
        )
    )
    if clash:
        raise HTTPException(status.HTTP_409_CONFLICT, "A stage with that name already exists.")

    stage = PipelineStage(
        pipeline_id=pipeline.id,
        name=data.name.strip(),
        position=data.position,
        probability=data.probability,
        is_won=data.is_won,
        is_lost=data.is_lost,
    )
    session.add(stage)
    session.commit()
    return service.serialize_stage(stage)


@router.patch("/stages/{stage_id}")
def update_stage(
    stage_id: str,
    data: StageUpdate,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        stage = service.ownership_checked_stage(session, ctx.organization, stage_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    values = data.model_dump(exclude_unset=True)
    is_won = values.get("is_won", stage.is_won)
    is_lost = values.get("is_lost", stage.is_lost)
    if is_won and is_lost:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A stage cannot be both won and lost.")

    if "name" in values and values["name"]:
        values["name"] = values["name"].strip()
        clash = session.scalar(
            select(PipelineStage).where(
                PipelineStage.pipeline_id == stage.pipeline_id,
                func.lower(PipelineStage.name) == values["name"].lower(),
                PipelineStage.id != stage.id,
            )
        )
        if clash:
            raise HTTPException(status.HTTP_409_CONFLICT, "A stage with that name already exists.")

    _apply_values(
        stage, values, {"name", "position", "probability", "is_won", "is_lost"}
    )
    session.commit()
    return service.serialize_stage(stage)


@router.delete("/stages/{stage_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_stage(
    stage_id: str,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        stage = service.ownership_checked_stage(session, ctx.organization, stage_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    used = session.scalar(
        select(func.count(Opportunity.id)).where(Opportunity.stage_id == stage.id)
    ) or 0
    if used:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Stage still has opportunities. Move them before deleting the stage.",
        )
    total = session.scalar(
        select(func.count(PipelineStage.id)).where(PipelineStage.pipeline_id == stage.pipeline_id)
    ) or 0
    if total <= 2:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A pipeline needs at least one open and one closed stage.",
        )
    session.delete(stage)
    session.commit()


# ------------------------------ opportunities ----------------------------


@router.get("/opportunities")
def list_opportunities(
    pipeline_id: str | None = None,
    stage_id: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    owner_id: str | None = None,
    lead_id: str | None = None,
    q: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    query = select(Opportunity).where(Opportunity.organization_id == ctx.org_id)
    if pipeline_id:
        query = query.where(Opportunity.pipeline_id == pipeline_id)
    if stage_id:
        query = query.where(Opportunity.stage_id == stage_id)
    if status_filter:
        query = query.where(Opportunity.status == status_filter)
    if owner_id:
        query = query.where(Opportunity.owner_id == owner_id)
    if lead_id:
        query = query.where(Opportunity.lead_id == lead_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.join(Lead, Opportunity.lead_id == Lead.id).where(
            or_(Opportunity.name.ilike(like), Lead.company_name.ilike(like))
        )
    rows = session.scalars(
        query.order_by(Opportunity.updated_at.desc()).limit(limit)
    ).all()
    return [service.serialize_opportunity(session, row) for row in rows]


@router.post("/opportunities", status_code=201)
def create_opportunity(
    data: OpportunityCreate,
    request: Request,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    lead = _require_lead(session, ctx, data.lead_id, claim=True)

    if data.pipeline_id:
        try:
            pipeline = service.ownership_checked_pipeline(session, ctx.organization, data.pipeline_id)
        except LookupError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    else:
        pipeline = service.ensure_default_pipeline(session, ctx.organization)

    stage = None
    if data.stage_id:
        try:
            stage = service.ownership_checked_stage(session, ctx.organization, data.stage_id)
        except LookupError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    if data.contact_id:
        contact = session.get(Contact, data.contact_id)
        if not contact or contact.lead_id != lead.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Contact does not belong to this company.")

    try:
        service.validate_owner(session, ctx.organization, data.owner_id)
        opportunity = service.create_opportunity(
            session,
            ctx.organization,
            lead=lead,
            pipeline=pipeline,
            stage=stage,
            name=data.name.strip(),
            amount_cents=data.amount_cents,
            currency=data.currency,
            expected_close_date=data.expected_close_date,
            owner_id=data.owner_id,
            contact_id=data.contact_id,
            source=data.source,
            source_detail=data.source_detail,
            custom_fields=data.custom_fields,
            user_id=ctx.user.id if ctx.user else None,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    _audit(
        session,
        ctx,
        request,
        "opportunity_created",
        "opportunity",
        opportunity.id,
        {"lead_id": lead.id, "amount_cents": opportunity.amount_cents},
    )
    session.commit()
    return service.serialize_opportunity(session, opportunity)


@router.get("/opportunities/{opportunity_id}")
def get_opportunity(
    opportunity_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    opportunity = _require_opportunity(session, ctx, opportunity_id)
    events = session.scalars(
        select(OpportunityStageEvent)
        .where(OpportunityStageEvent.opportunity_id == opportunity.id)
        .order_by(OpportunityStageEvent.changed_at.desc())
        .limit(100)
    ).all()
    stage_names = {
        stage.id: stage.name
        for stage in session.scalars(
            select(PipelineStage).where(PipelineStage.pipeline_id == opportunity.pipeline_id)
        ).all()
    }
    payload = service.serialize_opportunity(session, opportunity)
    payload["history"] = [
        {
            "from_stage": stage_names.get(event.from_stage_id),
            "to_stage": stage_names.get(event.to_stage_id),
            "from_status": event.from_status,
            "to_status": event.to_status,
            "note": event.note,
            "changed_at": event.changed_at,
            "changed_by_id": event.changed_by_id,
        }
        for event in events
    ]
    return payload


@router.patch("/opportunities/{opportunity_id}")
def update_opportunity(
    opportunity_id: str,
    data: OpportunityUpdate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    opportunity = _require_opportunity(session, ctx, opportunity_id)
    values = data.model_dump(exclude_unset=True)

    if "contact_id" in values and values["contact_id"]:
        contact = session.get(Contact, values["contact_id"])
        if not contact or contact.lead_id != opportunity.lead_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Contact does not belong to this company.")
    if "owner_id" in values:
        try:
            service.validate_owner(session, ctx.organization, values["owner_id"])
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    if "currency" in values and values["currency"]:
        values["currency"] = values["currency"].upper()
    if "name" in values and values["name"]:
        values["name"] = values["name"].strip()

    _apply_values(opportunity, values, {"name", "amount_cents", "currency", "custom_fields"})
    opportunity.updated_at = now()
    session.commit()
    return service.serialize_opportunity(session, opportunity)


@router.post("/opportunities/{opportunity_id}/stage")
def move_opportunity_stage(
    opportunity_id: str,
    data: StageChangeRequest,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    opportunity = _require_opportunity(session, ctx, opportunity_id)
    try:
        stage = service.ownership_checked_stage(session, ctx.organization, data.stage_id)
        opportunity = service.change_stage(
            session, opportunity, stage, ctx.user.id if ctx.user else None, note=data.note
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    return service.serialize_opportunity(session, opportunity)


@router.post("/opportunities/{opportunity_id}/close")
def close_opportunity(
    opportunity_id: str,
    data: CloseRequest,
    request: Request,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    opportunity = _require_opportunity(session, ctx, opportunity_id)
    if opportunity.status != "open":
        raise HTTPException(status.HTTP_409_CONFLICT, "This opportunity is already closed.")
    if data.status == "lost" and not (data.lost_reason or "").strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A lost reason is required.")

    opportunity = service.close_opportunity(
        session,
        opportunity,
        won=data.status == "won",
        lost_reason=data.lost_reason,
        user_id=ctx.user.id if ctx.user else None,
    )
    _audit(
        session,
        ctx,
        request,
        f"opportunity_{data.status}",
        "opportunity",
        opportunity.id,
        {"amount_cents": opportunity.amount_cents},
    )
    session.commit()
    return service.serialize_opportunity(session, opportunity)


# -------------------------------- reporting -------------------------------


@router.get("/summary")
def get_summary(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return service.executive_summary(session, ctx.organization)


@router.get("/pipeline-summary")
def get_pipeline_summary(
    pipeline_id: str | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    try:
        return service.pipeline_metrics(session, ctx.organization, pipeline_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.get("/forecast")
def get_sales_forecast(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Enterprise Sales Forecasting: Pipeline, Best Case, Committed, and Closed Won rollups."""
    opps = list(
        session.scalars(
            select(Opportunity).where(Opportunity.organization_id == ctx.org_id)
        ).all()
    )
    stages = {
        s.id: s.name
        for s in session.scalars(
            select(PipelineStage)
            .join(Pipeline, PipelineStage.pipeline_id == Pipeline.id)
            .where(Pipeline.organization_id == ctx.org_id)
        ).all()
    }
    open_opps = [o for o in opps if o.status == "open"]
    won_opps = [o for o in opps if o.is_won]

    pipeline_total = sum(float(o.amount or 0) for o in open_opps)
    weighted_total = sum(float(o.amount or 0) * (float(o.probability or 0) / 100.0) for o in open_opps)
    best_case = sum(float(o.amount or 0) for o in open_opps if (o.probability or 0) >= 50)
    committed = sum(float(o.amount or 0) for o in open_opps if (o.probability or 0) >= 75)
    closed_won = sum(float(o.amount or 0) for o in won_opps)

    by_stage: dict[str, dict] = {}
    for o in open_opps:
        st_name = stages.get(o.stage_id or "", "Unassigned")
        bucket = by_stage.setdefault(st_name, {"stage": st_name, "count": 0, "amount": 0.0, "weighted": 0.0})
        bucket["count"] += 1
        bucket["amount"] += float(o.amount or 0)
        bucket["weighted"] += float(o.amount or 0) * (float(o.probability or 0) / 100.0)

    base = get_predictive_revenue_forecast(ctx=ctx, session=session)
    base.update(
        {
            "currency": "INR",
            "open_count": len(open_opps),
            "won_count": len(won_opps),
            "pipeline_total": round(pipeline_total, 2),
            "weighted_forecast": round(weighted_total, 2),
            "best_case": round(best_case, 2),
            "committed": round(committed, 2),
            "closed_won": round(closed_won, 2),
            "by_stage": list(by_stage.values()),
        }
    )
    return base


@router.get("/deal-risks")
def get_deal_risks(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Detect stalled deals, overdue close dates, and missing buying-committee contacts."""
    from datetime import datetime, timedelta, timezone

    open_opps = list(
        session.scalars(
            select(Opportunity).where(
                Opportunity.organization_id == ctx.org_id,
                Opportunity.status == "open",
            )
        ).all()
    )
    now_dt = datetime.now(timezone.utc)
    stale_cutoff = now_dt - timedelta(days=14)
    risks = []

    for opp in open_opps:
        reasons = []
        if opp.expected_close_date:
            ecd = opp.expected_close_date
            if ecd.tzinfo is None:
                ecd = ecd.replace(tzinfo=timezone.utc)
            if ecd < now_dt:
                reasons.append("Expected close date has passed without closing.")
        if opp.updated_at:
            upd = opp.updated_at
            if upd.tzinfo is None:
                upd = upd.replace(tzinfo=timezone.utc)
            if upd < stale_cutoff:
                reasons.append("No deal stage movement or update in 14+ days.")
        if opp.lead_id:
            dm_count = session.scalar(
                select(func.count(Contact.id)).where(
                    Contact.lead_id == opp.lead_id,
                    Contact.organization_id == ctx.org_id,
                    Contact.is_key_decision_maker.is_(True),
                )
            ) or 0
            if dm_count == 0:
                reasons.append("No key decision-maker contact linked to account.")
        if float(opp.amount or 0) >= 50000 and (opp.probability or 0) < 40:
            reasons.append("High-value deal remains in low-confidence (<40%) stage.")

        if reasons:
            risks.append({
                "opportunity_id": opp.id,
                "name": opp.name,
                "amount": float(opp.amount or 0),
                "probability": opp.probability or 0,
                "risk_level": "high" if len(risks) >= 0 and len(reasons) >= 2 else "medium",
                "reasons": reasons,
                "recommended_action": "Schedule executive check-in or multi-thread decision makers.",
                "lead_id": opp.lead_id,
            })

    return {"total_at_risk": len(risks), "items": risks}


@router.get("/performance")
def get_sales_performance(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Rep-level quota/sales performance leaderboard strictly scoped to organization."""
    opps = list(
        session.scalars(
            select(Opportunity).where(Opportunity.organization_id == ctx.org_id)
        ).all()
    )
    members = list(
        session.execute(
            select(OrganizationMember, User)
            .join(User, OrganizationMember.user_id == User.id)
            .where(OrganizationMember.organization_id == ctx.org_id)
        ).all()
    )
    user_map = {u.id: (u.full_name or u.email) for _, u in members}

    stats: dict[str, dict] = {}
    for uid, name in user_map.items():
        stats[uid] = {
            "user_id": uid,
            "rep_name": name,
            "open_deals": 0,
            "pipeline_value": 0.0,
            "won_deals": 0,
            "won_revenue": 0.0,
            "lost_deals": 0,
            "win_rate_pct": 0.0,
        }

    for opp in opps:
        uid = opp.owner_id or "unassigned"
        if uid not in stats:
            stats[uid] = {
                "user_id": uid,
                "rep_name": user_map.get(uid, "Unassigned"),
                "open_deals": 0,
                "pipeline_value": 0.0,
                "won_deals": 0,
                "won_revenue": 0.0,
                "lost_deals": 0,
                "win_rate_pct": 0.0,
            }
        b = stats[uid]
        if opp.status == "open":
            b["open_deals"] += 1
            b["pipeline_value"] += float(opp.amount or 0)
        elif opp.is_won:
            b["won_deals"] += 1
            b["won_revenue"] += float(opp.amount or 0)
        elif opp.status == "lost":
            b["lost_deals"] += 1

    for b in stats.values():
        closed = b["won_deals"] + b["lost_deals"]
        b["win_rate_pct"] = round((b["won_deals"] / closed) * 100.0, 1) if closed > 0 else 0.0
        b["pipeline_value"] = round(b["pipeline_value"], 2)
        b["won_revenue"] = round(b["won_revenue"], 2)

    leaderboard = sorted(stats.values(), key=lambda x: (x["won_revenue"], x["pipeline_value"]), reverse=True)
    return {"reps": leaderboard}


# ---------------------------------- tasks --------------------------------


def _task_contacts(org_id: str):
    return select(Contact).join(Lead, Lead.id == Contact.lead_id).where(
        Lead.organization_id == org_id,
        or_(Contact.organization_id == org_id, Contact.organization_id.is_(None)),
    )


@router.get("/tasks")
def list_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    task_id: str | None = None,
    owner_id: str | None = None,
    lead_id: str | None = None,
    opportunity_id: str | None = None,
    overdue: bool = False,
    limit: int = Query(default=200, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    query = select(CrmTask).where(CrmTask.organization_id == ctx.org_id)
    if task_id:
        query = query.where(CrmTask.id == task_id)
    if status_filter:
        query = query.where(CrmTask.status == status_filter)
    if owner_id:
        query = query.where(CrmTask.owner_id == owner_id)
    if lead_id:
        query = query.where(CrmTask.lead_id == lead_id)
    if opportunity_id:
        query = query.where(CrmTask.opportunity_id == opportunity_id)
    if overdue:
        query = query.where(
            CrmTask.status == "open",
            CrmTask.due_at.is_not(None),
            CrmTask.due_at < now(),
        )
    rows = session.scalars(
        query.order_by(CrmTask.due_at.is_(None), CrmTask.due_at, CrmTask.created_at)
        .limit(limit)
    ).all()

    lead_ids = {r.lead_id for r in rows if r.lead_id}
    contact_ids = {r.contact_id for r in rows if getattr(r, "contact_id", None)}
    leads_map = {l.id: l for l in session.scalars(select(Lead).where(Lead.id.in_(lead_ids), Lead.organization_id == ctx.org_id)).all()} if lead_ids else {}
    contacts_map = {}
    if contact_ids:
        contacts_map = {
            contact.id: contact
            for contact in session.scalars(_task_contacts(ctx.org_id).where(Contact.id.in_(contact_ids)))
        }

    result = []
    for row in rows:
        st = service.serialize_task(row)
        l = leads_map.get(row.lead_id)
        c = contacts_map.get(getattr(row, "contact_id", None))
        st["company_name"] = l.company_name if l else None
        st["lifecycle_stage"] = l.lifecycle_stage if l else None
        st["is_customer"] = (l.lifecycle_stage == "customer") if l else False
        st["contact_name"] = c.name if c else None
        st["contact_title"] = c.title if c else None
        st["contact_phone"] = getattr(c, "phone", None) if c else None
        st["contact_email"] = c.email if c else None
        result.append(st)
    return result


@router.post("/tasks", status_code=201)
def create_task(
    data: TaskCreate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    if data.lead_id:
        _require_lead(session, ctx, data.lead_id, claim=True)
    if data.opportunity_id:
        _require_opportunity(session, ctx, data.opportunity_id)
    if data.contact_id and not session.scalar(
        _task_contacts(ctx.org_id).where(Contact.id == data.contact_id)
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contact not found.")
    try:
        service.validate_owner(session, ctx.organization, data.owner_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    task = CrmTask(
        organization_id=ctx.org_id,
        title=data.title.strip(),
        description=data.description,
        priority=data.priority,
        due_at=data.due_at,
        lead_id=data.lead_id,
        contact_id=data.contact_id,
        opportunity_id=data.opportunity_id,
        owner_id=data.owner_id or (ctx.user.id if ctx.user else None),
        created_by_id=ctx.user.id if ctx.user else None,
    )
    session.add(task)
    session.commit()
    return service.serialize_task(task)


@router.patch("/tasks/{task_id}")
def update_task(
    task_id: str,
    data: TaskUpdate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    task = _require_task(session, ctx, task_id)
    values = data.model_dump(exclude_unset=True)
    if "owner_id" in values:
        try:
            service.validate_owner(session, ctx.organization, values["owner_id"])
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    if values.get("status") == "done" and task.status != "done":
        task.completed_at = now()
    if values.get("status") == "open":
        task.completed_at = None

    _apply_values(task, values, {"title", "status", "priority"})
    task.updated_at = now()
    session.commit()
    return service.serialize_task(task)


@router.post("/tasks/{task_id}/complete")
def complete_task(
    task_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    task = _require_task(session, ctx, task_id)
    task.status = "done"
    task.completed_at = now()
    task.updated_at = now()

    if task.lead_id:
        lead = session.get(Lead, task.lead_id)
        if lead and lead.organization_id == ctx.org_id:
            session.add(
                Activity(
                    organization_id=ctx.org_id,
                    lead_id=lead.id,
                    opportunity_id=task.opportunity_id,
                    activity_type="task",
                    subject=f"Task completed: {task.title}",
                    owner_id=ctx.user.id if ctx.user else None,
                )
            )
    session.commit()
    return service.serialize_task(task)


# -------------------------------- activities -----------------------------


@router.get("/activities")
def list_activities(
    lead_id: str | None = None,
    opportunity_id: str | None = None,
    contact_id: str | None = None,
    activity_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    query = select(Activity).where(Activity.organization_id == ctx.org_id)
    if lead_id:
        query = query.where(Activity.lead_id == lead_id)
    if opportunity_id:
        query = query.where(Activity.opportunity_id == opportunity_id)
    if contact_id:
        query = query.where(Activity.contact_id == contact_id)
    if activity_type:
        query = query.where(Activity.activity_type == activity_type)
    rows = session.scalars(
        query.order_by(Activity.occurred_at.desc()).limit(limit)
    ).all()
    return [service.serialize_activity(row) for row in rows]


@router.post("/activities", status_code=201)
def create_activity(
    data: ActivityCreate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    if not (data.lead_id or data.opportunity_id or data.contact_id):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Link the activity to a lead, contact or opportunity.",
        )
    if data.lead_id:
        _require_lead(session, ctx, data.lead_id, claim=True)
    if data.opportunity_id:
        _require_opportunity(session, ctx, data.opportunity_id)
    if data.activity_type not in VALID_ACTIVITY_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown activity type.")

    activity = Activity(
        organization_id=ctx.org_id,
        lead_id=data.lead_id,
        contact_id=data.contact_id,
        opportunity_id=data.opportunity_id,
        activity_type=data.activity_type,
        subject=data.subject.strip(),
        body=data.body,
        owner_id=ctx.user.id if ctx.user else None,
        occurred_at=data.occurred_at or now(),
    )
    session.add(activity)
    session.commit()
    return service.serialize_activity(activity)


# -------------------------------- CRM leads ------------------------------


@router.get("/leads")
def list_crm_leads(
    query: str | None = None,
    qualification_status: str | None = None,
    lifecycle_stage: str | None = None,
    owner_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    statement = select(Lead).where(
        Lead.organization_id == ctx.org_id,
        Lead.merged_into_id.is_(None),
    )
    if query and query.strip():
        like = f"%{query.strip()}%"
        statement = statement.where(
            or_(Lead.company_name.ilike(like), Lead.domain.ilike(like), Lead.email.ilike(like))
        )
    if qualification_status:
        statement = statement.where(Lead.qualification_status == qualification_status)
    if lifecycle_stage:
        statement = statement.where(Lead.lifecycle_stage == lifecycle_stage)
    if owner_id:
        statement = statement.where(Lead.owner_id == owner_id)
    rows = session.scalars(
        statement.order_by(Lead.score.desc(), Lead.company_name).limit(limit)
    ).all()
    return [service.serialize_lead(lead) for lead in rows]


@router.get("/leads/export.xlsx")
def export_crm_leads_xlsx(
    query: str | None = None,
    qualification_status: str | None = None,
    lifecycle_stage: str | None = None,
    owner_id: str | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Export every CRM lead for the tenant as .xlsx — data portability for customers.

    Accepts the same filters as GET /leads; omitting them exports all leads.
    Declared before /leads/{lead_id} so 'export.xlsx' is not treated as an ID.
    """
    from openpyxl import Workbook

    statement = select(Lead).where(
        Lead.organization_id == ctx.org_id,
        Lead.merged_into_id.is_(None),
    )
    if query and query.strip():
        like = f"%{query.strip()}%"
        statement = statement.where(
            or_(Lead.company_name.ilike(like), Lead.domain.ilike(like), Lead.email.ilike(like))
        )
    if qualification_status:
        statement = statement.where(Lead.qualification_status == qualification_status)
    if lifecycle_stage:
        statement = statement.where(Lead.lifecycle_stage == lifecycle_stage)
    if owner_id:
        statement = statement.where(Lead.owner_id == owner_id)

    leads = [
        service.serialize_lead(lead)
        for lead in session.scalars(statement.order_by(Lead.company_name)).all()
    ]

    columns = [
        "id", "company_name", "domain", "email", "phone", "designation",
        "location", "industry", "revenue", "score", "lifecycle_stage",
        "qualification_status", "source", "owner_id", "remarks", "custom_fields",
    ]
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Leads"
    sheet.append(columns)
    for lead in leads:
        sheet.append([
            json.dumps(lead.get("custom_fields"), ensure_ascii=False)
            if column == "custom_fields" and lead.get("custom_fields")
            else lead.get(column)
            for column in columns
        ])

    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    filename = f"insightpilots-leads-{now().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.patch("/leads/{lead_id}")
def update_crm_lead(
    lead_id: str,
    data: LeadCrmUpdate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    lead = _require_lead(session, ctx, lead_id)
    values = data.model_dump(exclude_unset=True)

    if "owner_id" in values and values["owner_id"] != lead.owner_id and not ctx.has_role("manager"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only a manager or administrator can reassign lead ownership.",
        )
    if "owner_id" in values:
        try:
            service.validate_owner(session, ctx.organization, values["owner_id"])
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    if values.get("lifecycle_stage") and values["lifecycle_stage"] not in VALID_LIFECYCLE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown lifecycle stage.")
    if values.get("qualification_status") and values["qualification_status"] not in VALID_QUALIFICATIONS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown qualification status.")

    _apply_values(
        lead,
        values,
        {"company_name", "email", "phone", "designation", "location", "revenue", "remarks", "lifecycle_stage", "qualification_status", "custom_fields", "score"},
    )
    service.recalculate_lead_score(session, lead, commit=False)
    session.commit()
    return service.serialize_lead(lead)


@router.get("/leads/{lead_id}")
def get_single_lead(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    lead = _require_lead(session, ctx, lead_id)
    return service.serialize_lead(lead)


@router.post("/leads/{lead_id}/score")
def rescore_lead(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    lead = _require_lead(session, ctx, lead_id)
    score, factors = service.recalculate_lead_score(session, lead)
    return {"lead_id": lead.id, "score": score, "factors": factors}


@router.get("/leads/{lead_id}/duplicates")
def get_lead_duplicates(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    lead = _require_lead(session, ctx, lead_id)
    return [
        {"lead": service.serialize_lead(item["lead"]), "reasons": item["reasons"]}
        for item in service.find_duplicate_leads(session, ctx.organization, lead)
    ]


@router.post("/leads/{lead_id}/merge")
def merge_lead_records(
    lead_id: str,
    data: MergeRequest,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    lead = _require_lead(session, ctx, lead_id)
    if lead.merged_into_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "This lead has already been merged.")
    if lead_id in data.source_lead_ids:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A lead cannot be merged into itself.")

    moved = service.merge_leads(session, ctx.organization, lead, data.source_lead_ids)
    _audit(
        session,
        ctx,
        request,
        "leads_merged",
        "lead",
        lead.id,
        {"sources": data.source_lead_ids, "moved": moved},
    )
    session.commit()
    service.recalculate_lead_score(session, lead)
    return {"target": service.serialize_lead(lead), "moved": moved}


@router.get("/leads/{lead_id}/timeline")
def get_lead_timeline(
    lead_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    lead = _require_lead(session, ctx, lead_id)
    activities = session.scalars(
        select(Activity)
        .where(Activity.organization_id == ctx.org_id, Activity.lead_id == lead.id)
        .order_by(Activity.occurred_at.desc())
        .limit(limit)
    ).all()
    opportunities = session.scalars(
        select(Opportunity)
        .where(Opportunity.organization_id == ctx.org_id, Opportunity.lead_id == lead.id)
        .order_by(Opportunity.created_at.desc())
    ).all()
    tasks = session.scalars(
        select(CrmTask)
        .where(CrmTask.organization_id == ctx.org_id, CrmTask.lead_id == lead.id)
        .order_by(CrmTask.created_at.desc())
        .limit(limit)
    ).all()
    return {
        "lead": service.serialize_lead(lead),
        "activities": [service.serialize_activity(item) for item in activities],
        "opportunities": [service.serialize_opportunity(session, item) for item in opportunities],
        "tasks": [service.serialize_task(item) for item in tasks],
    }


@router.get("/owners")
def list_owners(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    rows = session.execute(
        select(OrganizationMember, User)
        .join(User, OrganizationMember.user_id == User.id)
        .where(
            OrganizationMember.organization_id == ctx.org_id,
            OrganizationMember.status == "active",
        )
        .order_by(User.full_name, User.email)
    ).all()
    return [
        {
            "id": user.id,
            "name": user.full_name or user.email,
            "email": user.email,
            "role": member.role,
        }
        for member, user in rows
    ]


# ------------------------------ custom fields ----------------------------


@router.get("/custom-fields")
def list_custom_fields(
    entity: str | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    query = select(CustomFieldDefinition).where(
        CustomFieldDefinition.organization_id == ctx.org_id
    )
    if entity:
        query = query.where(CustomFieldDefinition.entity == entity)
    rows = session.scalars(
        query.order_by(CustomFieldDefinition.entity, CustomFieldDefinition.position)
    ).all()
    return [
        {
            "id": row.id,
            "entity": row.entity,
            "key": row.key,
            "label": row.label,
            "field_type": row.field_type,
            "options": row.options or [],
            "is_required": row.is_required,
            "position": row.position,
        }
        for row in rows
    ]


@router.post("/custom-fields", status_code=201)
def create_custom_field(
    data: CustomFieldCreate,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    clash = session.scalar(
        select(CustomFieldDefinition).where(
            CustomFieldDefinition.organization_id == ctx.org_id,
            CustomFieldDefinition.entity == data.entity,
            CustomFieldDefinition.key == data.key,
        )
    )
    if clash:
        raise HTTPException(status.HTTP_409_CONFLICT, "This custom field key already exists.")

    field = CustomFieldDefinition(
        organization_id=ctx.org_id,
        entity=data.entity,
        key=data.key,
        label=data.label.strip(),
        field_type=data.field_type,
        options=data.options,
        is_required=data.is_required,
        position=data.position,
    )
    session.add(field)
    session.commit()
    return {
        "id": field.id,
        "entity": field.entity,
        "key": field.key,
        "label": field.label,
        "field_type": field.field_type,
        "options": field.options or [],
        "is_required": field.is_required,
        "position": field.position,
    }


@router.patch("/custom-fields/{field_id}")
def update_custom_field(
    field_id: str,
    data: CustomFieldUpdate,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    field = session.get(CustomFieldDefinition, field_id)
    if not field or field.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Custom field not found.")
    _apply_values(
        field,
        data.model_dump(exclude_unset=True),
        {"label", "field_type", "options", "is_required", "position"},
    )
    session.commit()
    return {
        "id": field.id,
        "entity": field.entity,
        "key": field.key,
        "label": field.label,
        "field_type": field.field_type,
        "options": field.options or [],
        "is_required": field.is_required,
        "position": field.position,
    }


@router.delete("/custom-fields/{field_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_custom_field(
    field_id: str,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    field = session.get(CustomFieldDefinition, field_id)
    if not field or field.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Custom field not found.")
    session.delete(field)
    session.commit()


# ------------------------------- saved views -----------------------------


@router.get("/views")
def list_saved_views(
    entity: str | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    query = select(SavedView).where(SavedView.organization_id == ctx.org_id)
    if entity:
        query = query.where(SavedView.entity == entity)
    rows = session.scalars(query.order_by(SavedView.created_at.desc())).all()
    return [
        {
            "id": row.id,
            "name": row.name,
            "entity": row.entity,
            "filters": row.filters or {},
            "is_shared": row.is_shared,
            "user_id": row.user_id,
        }
        for row in rows
    ]


@router.post("/views", status_code=201)
def create_saved_view(
    data: SavedViewCreate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    view = SavedView(
        organization_id=ctx.org_id,
        user_id=ctx.user.id if ctx.user else None,
        entity=data.entity,
        name=data.name.strip(),
        filters=data.filters,
        is_shared=data.is_shared,
    )
    session.add(view)
    session.commit()
    return {
        "id": view.id,
        "name": view.name,
        "entity": view.entity,
        "filters": view.filters or {},
        "is_shared": view.is_shared,
        "user_id": view.user_id,
    }


@router.delete("/views/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_view(
    view_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    view = session.get(SavedView, view_id)
    if not view or view.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Saved view not found.")
    if view.user_id and ctx.user and view.user_id != ctx.user.id and not ctx.has_role("manager"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This saved view belongs to another user.")
    session.delete(view)
    session.commit()


# -------------------------- Data Migration Wizard -------------------------


@router.post("/import-migration", status_code=status.HTTP_201_CREATED)
def import_migration_data(
    payload: dict,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Data migration endpoint for importing CRM data from HubSpot, Salesforce, Zoho, or CSV spreadsheets."""
    source = payload.get("source", "csv").lower()
    records = payload.get("records", [])
    if not isinstance(records, list):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Field 'records' must be a list of objects.")

    imported_leads = 0
    imported_deals = 0

    for r in records:
        if not isinstance(r, dict):
            continue

        company_name = (
            r.get("company_name")
            or r.get("Company Name")
            or r.get("Account Name")
            or r.get("Company")
            or "Unknown Company"
        ).strip()

        domain = (
            r.get("domain")
            or r.get("Website")
            or r.get("Company Domain Name")
            or r.get("domain_name")
        )
        if domain:
            domain = domain.strip().lower().replace("https://", "").replace("http://", "").split("/")[0]

        email = (
            r.get("email")
            or r.get("Email Address")
            or r.get("Contact Email")
            or r.get("Email")
        )
        if email:
            email = email.strip().lower()

        phone = r.get("phone") or r.get("Phone Number") or r.get("Mobile")
        if phone:
            phone = str(phone).strip()

        # Check existing lead in organization
        lead = None
        if domain:
            lead = session.scalar(
                select(Lead).where(Lead.organization_id == ctx.org_id, Lead.domain == domain)
            )
        if not lead and email:
            lead = session.scalar(
                select(Lead).where(Lead.organization_id == ctx.org_id, Lead.email == email)
            )

        if not lead:
            comp_key = re.sub(r"[^a-zA-Z0-9]+", "-", company_name.lower()).strip("-") or "company"
            lead = Lead(
                organization_id=ctx.org_id,
                company_name=company_name,
                company_key=comp_key,
                domain=domain,
                email=email,
                phone=phone,
                source=f"migration_{source}",
                lifecycle_stage="lead",
            )
            session.add(lead)
            session.flush()
            imported_leads += 1

        # Check for deal / opportunity data
        deal_name = r.get("deal_name") or r.get("Deal Name") or r.get("Opportunity Name")
        deal_amount = r.get("amount") or r.get("Deal Amount") or r.get("Deal Value") or r.get("Amount")
        if deal_name or deal_amount:
            try:
                amt = float(deal_amount) if deal_amount else 0.0
            except (ValueError, TypeError):
                amt = 0.0

            pipeline = session.scalar(
                select(Pipeline).where(Pipeline.organization_id == ctx.org_id).order_by(Pipeline.is_default.desc())
            )
            first_stage = session.scalar(
                select(PipelineStage).where(
                    PipelineStage.pipeline_id == (pipeline.id if pipeline else None),
                ).order_by(PipelineStage.position)
            ) if pipeline else None

            opp = Opportunity(
                organization_id=ctx.org_id,
                lead_id=lead.id,
                pipeline_id=pipeline.id if pipeline else None,
                stage_id=first_stage.id if first_stage else None,
                name=deal_name or f"{company_name} - Solution Expansion",
                amount=amt,
                currency="USD",
                owner_id=ctx.user.id if ctx.user else None,
            )
            session.add(opp)
            imported_deals += 1

    session.commit()
    return {
        "status": "success",
        "source": source,
        "records_processed": len(records),
        "imported_leads": imported_leads,
        "imported_deals": imported_deals,
    }


# -------------------------------- industry templates -------------------------------


@router.get("/templates")
def get_industry_templates():
    """Retrieve catalog of pre-packaged industry operating templates."""
    from app.crm.templates_catalog import list_templates
    return list_templates()


@router.post("/templates/apply")
def apply_crm_industry_template(
    payload: dict,
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    """Apply an industry operating template (stages, fields, workflows) to the organization."""
    from app.crm.templates_catalog import apply_industry_template
    template_id = payload.get("template_id")
    if not template_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "template_id is required.")
    try:
        return apply_industry_template(session, ctx.org_id, template_id)
    except LookupError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(e))


# -------------------------------- predictive forecasting & deal risk -------------------------------


@router.get("/forecast")
def get_predictive_revenue_forecast(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Predictive revenue forecast and AI deal slippage risk analysis."""
    from datetime import datetime, timezone, timedelta

    opportunities = session.scalars(
        select(Opportunity).where(
            Opportunity.organization_id == ctx.org_id,
            Opportunity.status == "open",
        )
    ).all()

    stages = {s.id: s for s in session.scalars(select(PipelineStage)).all()}
    leads = {l.id: l for l in session.scalars(select(Lead).where(Lead.organization_id == ctx.org_id)).all()}

    # Contact count per lead to detect single-threaded risk
    contact_counts = dict(
        session.execute(
            select(Contact.lead_id, func.count(Contact.id)).group_by(Contact.lead_id)
        ).all()
    )

    total_pipeline_cents = sum(o.amount_cents for o in opportunities)
    rep_weighted_cents = 0
    ai_projected_cents = 0

    single_threaded_deals = []
    buyer_silence_deals = []
    now_utc = datetime.now(timezone.utc)

    for o in opportunities:
        stage = stages.get(o.stage_id)
        prob = stage.probability if stage else o.probability
        rep_weighted_cents += int(o.amount_cents * (prob / 100.0))

        # Check single-threaded risk (fewer than 2 contacts)
        c_count = contact_counts.get(o.lead_id, 0)
        is_single_threaded = c_count < 2

        # Check silence (> 7 days since updated or created)
        dt = o.updated_at or o.created_at
        if dt:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            days_idle = (now_utc - dt).days
        else:
            days_idle = 0
        is_silent = days_idle > 7

        # AI probability adjustment
        ai_prob = prob
        if is_single_threaded:
            ai_prob = max(10, ai_prob - 20)
            single_threaded_deals.append({
                "opportunity_id": o.id,
                "name": o.name,
                "amount": o.amount,
                "company_name": leads.get(o.lead_id).company_name if leads.get(o.lead_id) else "Account",
                "risk": "Single-threaded: Only 1 stakeholder engaged. Needs buying committee expansion.",
            })
        if is_silent:
            ai_prob = max(5, ai_prob - 25)
            buyer_silence_deals.append({
                "opportunity_id": o.id,
                "name": o.name,
                "amount": o.amount,
                "company_name": leads.get(o.lead_id).company_name if leads.get(o.lead_id) else "Account",
                "days_silent": days_idle,
                "risk": f"Buyer silence: No logged touchpoint in {days_idle} days.",
            })

        ai_projected_cents += int(o.amount_cents * (ai_prob / 100.0))

    return {
        "currency": "INR",
        "total_pipeline_cents": total_pipeline_cents,
        "total_pipeline_formatted": f"₹{total_pipeline_cents / 100:,.0f}",
        "rep_weighted_commit_cents": rep_weighted_cents,
        "rep_weighted_commit_formatted": f"₹{rep_weighted_cents / 100:,.0f}",
        "ai_projected_commit_cents": ai_projected_cents,
        "ai_projected_commit_formatted": f"₹{ai_projected_cents / 100:,.0f}",
        "deal_count": len(opportunities),
        "single_threaded_risk_count": len(single_threaded_deals),
        "single_threaded_deals": single_threaded_deals[:5],
        "buyer_silence_risk_count": len(buyer_silence_deals),
        "buyer_silence_deals": buyer_silence_deals[:5],
    }


# --- 1.4 Territories, Lead Routing, Playbooks, Account Hierarchy & Bulk Updates ---

@router.get("/territories")
def list_territories(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.crm.models import CrmTerritory

    rows = session.scalars(select(CrmTerritory).where(CrmTerritory.organization_id == ctx.org_id)).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "regions": r.regions,
            "industries": r.industries,
            "owner_user_id": r.owner_user_id,
        }
        for r in rows
    ]


@router.post("/territories", status_code=201)
def create_territory(
    payload: dict,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    from app.crm.models import CrmTerritory

    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Territory name is required.")
    ter = CrmTerritory(
        organization_id=ctx.org_id,
        name=name,
        regions=[str(x) for x in (payload.get("regions") or [])],
        industries=[str(x) for x in (payload.get("industries") or [])],
        owner_user_id=payload.get("owner_user_id") or ctx.user_id,
    )
    session.add(ter)
    session.commit()
    session.refresh(ter)
    return {"id": ter.id, "name": ter.name, "owner_user_id": ter.owner_user_id}


@router.post("/leads/{lead_id}/route")
def route_lead_by_territory(
    lead_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Routes a lead to the matching territory owner (by region or industry)."""
    from app.crm.models import CrmTerritory

    lead = session.scalar(select(Lead).where(Lead.id == lead_id, Lead.organization_id == ctx.org_id))
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    territories = session.scalars(select(CrmTerritory).where(CrmTerritory.organization_id == ctx.org_id)).all()
    loc = (lead.location or "").lower()
    ind = (lead.industry or "").lower()
    matched = None
    for t in territories:
        if any(r.lower() in loc for r in (t.regions or [])) or any(i.lower() in ind for i in (t.industries or [])):
            matched = t
            break
    if not matched and territories:
        matched = territories[0]
    assigned_owner = matched.owner_user_id if matched else ctx.user_id
    lead.owner_id = assigned_owner
    session.commit()
    return {
        "lead_id": lead.id,
        "assigned_owner_id": assigned_owner,
        "territory": matched.name if matched else "default_rep",
    }


@router.get("/playbooks")
def list_sales_playbooks(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.crm.models import SalesPlaybook

    rows = session.scalars(select(SalesPlaybook).where(SalesPlaybook.organization_id == ctx.org_id)).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "framework": r.framework,
            "stage_name": r.stage_name,
            "checklist_items": r.checklist_items,
            "talk_track": r.talk_track,
        }
        for r in rows
    ]


@router.post("/playbooks", status_code=201)
def create_sales_playbook(
    payload: dict,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    from app.crm.models import SalesPlaybook

    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Playbook name is required.")
    pb = SalesPlaybook(
        organization_id=ctx.org_id,
        name=name,
        framework=str(payload.get("framework") or "MEDDIC"),
        stage_name=str(payload.get("stage_name") or "Discovery"),
        checklist_items=list(payload.get("checklist_items") or []),
        talk_track=payload.get("talk_track"),
    )
    session.add(pb)
    session.commit()
    session.refresh(pb)
    return {"id": pb.id, "name": pb.name, "framework": pb.framework, "stage_name": pb.stage_name}


@router.get("/accounts/{lead_id}/hierarchy")
def get_account_hierarchy(
    lead_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    from app.crm.models import AccountHierarchyLink

    children = session.scalars(
        select(AccountHierarchyLink).where(
            AccountHierarchyLink.organization_id == ctx.org_id,
            AccountHierarchyLink.parent_lead_id == lead_id,
        )
    ).all()
    parents = session.scalars(
        select(AccountHierarchyLink).where(
            AccountHierarchyLink.organization_id == ctx.org_id,
            AccountHierarchyLink.child_lead_id == lead_id,
        )
    ).all()
    return {
        "lead_id": lead_id,
        "parent_links": [{"id": p.id, "parent_lead_id": p.parent_lead_id, "relationship_type": p.relationship_type} for p in parents],
        "subsidiaries": [{"id": c.id, "child_lead_id": c.child_lead_id, "relationship_type": c.relationship_type} for c in children],
    }


@router.post("/accounts/{lead_id}/hierarchy", status_code=201)
def add_account_hierarchy_link(
    lead_id: str,
    payload: dict,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    from app.crm.models import AccountHierarchyLink

    child_lead_id = str(payload.get("child_lead_id") or "").strip()
    if not child_lead_id or child_lead_id == lead_id:
        raise HTTPException(status_code=400, detail="Valid distinct child_lead_id is required.")
    link = AccountHierarchyLink(
        organization_id=ctx.org_id,
        parent_lead_id=lead_id,
        child_lead_id=child_lead_id,
        relationship_type=str(payload.get("relationship_type") or "subsidiary"),
    )
    session.add(link)
    session.commit()
    session.refresh(link)
    return {"id": link.id, "parent_lead_id": lead_id, "child_lead_id": child_lead_id}


@router.post("/leads/bulk-update")
def bulk_update_leads(
    payload: dict,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Bulk updates lifecycle_stage or owner_id across tenant leads."""
    lead_ids = [str(x) for x in (payload.get("lead_ids") or []) if x]
    if not lead_ids:
        raise HTTPException(status_code=400, detail="lead_ids is required.")
    leads = session.scalars(select(Lead).where(Lead.organization_id == ctx.org_id, Lead.id.in_(lead_ids))).all()
    updated = 0
    for lead in leads:
        if "lifecycle_stage" in payload and payload["lifecycle_stage"]:
            lead.lifecycle_stage = str(payload["lifecycle_stage"])
        if "owner_id" in payload and payload["owner_id"]:
            lead.owner_id = str(payload["owner_id"])
        updated += 1
    session.commit()
    return {"updated_count": updated}



