"""Industry edition catalog, application and tenant configuration API."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.auth.models import AuditLog, Organization
from app.crm.models import Pipeline, PipelineStage
from app.database import get_db
from app.industries.catalog import INDUSTRY_EDITIONS, get_edition
from app.industries.models import IndustryEditionConfig
from app.industries.schemas import IndustryConfigUpdate

router = APIRouter(prefix="/industries", tags=["Industry Editions"])


def serialize_config(config: IndustryEditionConfig) -> dict:
    return {
        "id": config.id,
        "edition_key": config.edition_key,
        "name": config.name,
        "description": config.description,
        "is_active": config.is_active,
        "terminology": config.terminology or {},
        "pipeline_stages": config.pipeline_stages or [],
        "qualification_fields": config.qualification_fields or [],
        "enabled_modules": config.enabled_modules or [],
        "dashboard_widgets": config.dashboard_widgets or [],
        "pipeline_id": config.pipeline_id,
        "created_at": config.created_at,
        "updated_at": config.updated_at,
    }


def _active_config(session: Session, org_id: str) -> IndustryEditionConfig | None:
    return session.scalar(
        select(IndustryEditionConfig).where(
            IndustryEditionConfig.organization_id == org_id,
            IndustryEditionConfig.is_active.is_(True),
        )
    )


def _audit(
    session: Session,
    ctx: TenantContext,
    request: Request,
    action: str,
    resource_id: str,
    details: dict | None = None,
) -> None:
    session.add(
        AuditLog(
            organization_id=ctx.org_id,
            user_id=ctx.user.id if ctx.user else None,
            action=action,
            resource_type="industry_edition",
            resource_id=resource_id,
            details=details or {},
            ip_address=request.client.host if request.client else None,
        )
    )


@router.get("/editions")
def list_industry_editions(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    active = _active_config(session, ctx.org_id)
    active_key = active.edition_key if active else None
    return [
        {**spec, "applied": spec["key"] == active_key}
        for spec in INDUSTRY_EDITIONS.values()
    ]


@router.get("/editions/{edition_key}")
def get_industry_edition(
    edition_key: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    spec = get_edition(edition_key)
    if not spec:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Industry edition not found.")
    config = session.scalar(
        select(IndustryEditionConfig).where(
            IndustryEditionConfig.organization_id == ctx.org_id,
            IndustryEditionConfig.edition_key == spec["key"],
        )
    )
    return {
        **spec,
        "applied": bool(config and config.is_active),
        "config": serialize_config(config) if config else None,
    }


@router.get("/config")
def get_industry_config(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    active = _active_config(session, ctx.org_id)
    return {
        "active": active is not None,
        "edition_key": active.edition_key if active else None,
        "config": serialize_config(active) if active else None,
        "available_editions": list(INDUSTRY_EDITIONS.keys()),
    }


@router.post("/editions/{edition_key}/apply", status_code=201)
def apply_industry_edition(
    edition_key: str,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    spec = get_edition(edition_key)
    if not spec:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Industry edition not found.")
    key = spec["key"]

    for other in session.scalars(
        select(IndustryEditionConfig).where(
            IndustryEditionConfig.organization_id == ctx.org_id,
            IndustryEditionConfig.is_active.is_(True),
            IndustryEditionConfig.edition_key != key,
        )
    ).all():
        other.is_active = False

    config = session.scalar(
        select(IndustryEditionConfig).where(
            IndustryEditionConfig.organization_id == ctx.org_id,
            IndustryEditionConfig.edition_key == key,
        )
    )
    if config is None:
        config = IndustryEditionConfig(
            organization_id=ctx.org_id,
            edition_key=key,
            name=spec["name"],
        )
        session.add(config)

    config.name = spec["name"]
    config.description = spec["description"]
    config.is_active = True
    config.terminology = dict(spec.get("terminology") or {})
    config.pipeline_stages = [
        {
            "name": stage["name"],
            "probability": stage["probability"],
            "is_won": stage["is_won"],
            "is_lost": stage["is_lost"],
        }
        for stage in spec["lifecycle"]
    ]
    config.qualification_fields = list(spec.get("qualification_fields") or [])
    config.enabled_modules = list(spec.get("enabled_modules") or [])
    config.dashboard_widgets = ["pipeline", "leads", "tasks", "conversion"]
    config.applied_by_id = ctx.user.id if ctx.user else None
    session.flush()

    pipeline = session.get(Pipeline, config.pipeline_id) if config.pipeline_id else None
    stages_created = 0
    if pipeline is None:
        pipeline_name = f"{spec['name']} Pipeline"
        pipeline = session.scalar(
            select(Pipeline).where(
                Pipeline.organization_id == ctx.org_id,
                Pipeline.name == pipeline_name,
                Pipeline.is_archived.is_(False),
            )
        )
        if pipeline is None:
            pipeline = Pipeline(
                organization_id=ctx.org_id,
                name=pipeline_name,
                description=spec["description"],
                is_default=False,
                position=0,
            )
            session.add(pipeline)
            session.flush()
            for position, stage in enumerate(spec["lifecycle"]):
                session.add(
                    PipelineStage(
                        pipeline_id=pipeline.id,
                        name=stage["name"][:120],
                        position=position,
                        probability=int(stage["probability"]),
                        is_won=bool(stage["is_won"]),
                        is_lost=bool(stage["is_lost"]),
                    )
                )
                stages_created += 1
            session.flush()
        config.pipeline_id = pipeline.id

    org = session.get(Organization, ctx.org_id)
    if org is not None:
        settings = dict(org.settings or {})
        settings["industry_edition"] = key
        org.settings = settings

    _audit(
        session,
        ctx,
        request,
        "industry_edition_applied",
        config.id,
        {"edition_key": key, "pipeline_id": config.pipeline_id},
    )
    session.commit()
    session.refresh(config)
    return {
        "config": serialize_config(config),
        "pipeline": {
            "id": pipeline.id,
            "name": pipeline.name,
            "stages_created": stages_created,
        },
    }


@router.patch("/config")
def update_industry_config(
    data: IndustryConfigUpdate,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    config = _active_config(session, ctx.org_id)
    if config is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No active industry edition. Apply one first.")
    values = data.model_dump(exclude_unset=True)
    for field in ("terminology", "qualification_fields", "enabled_modules", "dashboard_widgets"):
        if field in values and values[field] is not None:
            setattr(config, field, values[field])
    _audit(
        session,
        ctx,
        request,
        "industry_edition_updated",
        config.id,
        {"edition_key": config.edition_key, "fields": sorted(values.keys())},
    )
    session.commit()
    session.refresh(config)
    return serialize_config(config)


@router.delete("/config")
def reset_industry_config(
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    config = _active_config(session, ctx.org_id)
    if config is None:
        return {"reset": True, "edition_key": None}
    config.is_active = False
    org = session.get(Organization, ctx.org_id)
    if org is not None and org.settings:
        settings = dict(org.settings or {})
        settings.pop("industry_edition", None)
        org.settings = settings
    _audit(
        session,
        ctx,
        request,
        "industry_edition_reset",
        config.id,
        {"edition_key": config.edition_key},
    )
    session.commit()
    return {"reset": True, "edition_key": config.edition_key}
