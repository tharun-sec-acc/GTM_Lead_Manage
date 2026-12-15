"""Authenticated portal management API: configurations, invitations, members, reviews."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.auth.models import AuditLog
from app.config import settings
from app.database import get_db
from app.portals import service
from app.portals.schemas import (
    ComplianceReviewRequest,
    DealReviewRequest,
    PortalConfigCreate,
    PortalConfigUpdate,
    PortalInvitationCreate,
    PortalMemberCreate,
)

router = APIRouter(prefix="/portals", tags=["Portals"])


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


def _config_or_404(session: Session, ctx: TenantContext, portal_id: str):
    try:
        return service.get_config(session, ctx.org_id, portal_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


# ----------------------- partner deals & vendor compliance ------------------


@router.get("/deals")
def list_partner_deals(
    portal_configuration_id: str | None = None,
    deal_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=200, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    rows = service.list_deals(
        session,
        ctx.org_id,
        portal_configuration_id=portal_configuration_id,
        deal_status=deal_status,
        limit=limit,
    )
    return [service.serialize_deal(row) for row in rows]


@router.patch("/deals/{deal_id}")
def review_partner_deal(
    deal_id: str,
    data: DealReviewRequest,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        deal = service.review_deal(
            session,
            ctx.org_id,
            deal_id,
            status=data.status,
            review_note=data.review_note,
            reviewer_id=ctx.user.id if ctx.user else None,
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _audit(
        session,
        ctx,
        request,
        "portal_deal_reviewed",
        "partner_deal",
        deal.id,
        {"status": deal.status},
    )
    session.commit()
    return service.serialize_deal(deal)


@router.get("/compliance")
def list_vendor_compliance(
    portal_configuration_id: str | None = None,
    submission_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=200, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    rows = service.list_compliance_submissions(
        session,
        ctx.org_id,
        portal_configuration_id=portal_configuration_id,
        submission_status=submission_status,
        limit=limit,
    )
    return [service.serialize_compliance(row) for row in rows]


@router.patch("/compliance/{submission_id}")
def review_vendor_compliance(
    submission_id: str,
    data: ComplianceReviewRequest,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        submission = service.review_compliance(
            session,
            ctx.org_id,
            submission_id,
            status=data.status,
            review_note=data.review_note,
            reviewer_id=ctx.user.id if ctx.user else None,
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _audit(
        session,
        ctx,
        request,
        "portal_compliance_reviewed",
        "vendor_compliance",
        submission.id,
        {"status": submission.status},
    )
    session.commit()
    return service.serialize_compliance(submission)


# --------------------------- portal configurations --------------------------


@router.get("")
def list_portals(
    portal_type: str | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return [service.serialize_config(c) for c in service.list_configs(session, ctx.org_id, portal_type)]


@router.post("", status_code=201)
def create_portal(
    data: PortalConfigCreate,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        config = service.create_config(
            session,
            ctx.org_id,
            created_by_id=ctx.user.id if ctx.user else None,
            portal_type=data.portal_type,
            name=data.name,
            slug=data.slug,
            description=data.description,
            welcome_message=data.welcome_message,
            theme_color=data.theme_color,
            enabled_modules=data.enabled_modules,
            custom_navigation=data.custom_navigation,
            is_active=data.is_active,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _audit(
        session,
        ctx,
        request,
        "portal_created",
        "portal_configuration",
        config.id,
        {"portal_type": config.portal_type, "slug": config.slug},
    )
    session.commit()
    return service.serialize_config(config)


@router.get("/{portal_id}")
def get_portal(
    portal_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return service.serialize_config(_config_or_404(session, ctx, portal_id))


@router.patch("/{portal_id}")
def update_portal(
    portal_id: str,
    data: PortalConfigUpdate,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    config = _config_or_404(session, ctx, portal_id)
    service.update_config(session, config, data.model_dump(exclude_unset=True))
    _audit(
        session,
        ctx,
        request,
        "portal_updated",
        "portal_configuration",
        config.id,
        {"portal_type": config.portal_type},
    )
    session.commit()
    return service.serialize_config(config)


@router.delete("/{portal_id}")
def delete_portal(
    portal_id: str,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    config = _config_or_404(session, ctx, portal_id)
    config_id = config.id
    service.delete_config(session, config)
    _audit(
        session,
        ctx,
        request,
        "portal_deleted",
        "portal_configuration",
        config_id,
    )
    session.commit()
    return {"deleted": True, "id": config_id}


@router.get("/{portal_id}/dashboard")
def portal_admin_dashboard(
    portal_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    config = _config_or_404(session, ctx, portal_id)
    return service.admin_dashboard(session, ctx.org_id, config)


# ------------------------------ invitations ---------------------------------


@router.get("/{portal_id}/invitations")
def list_portal_invitations(
    portal_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    config = _config_or_404(session, ctx, portal_id)
    return [service.serialize_invitation(i) for i in service.list_invitations(session, ctx.org_id, config.id)]


@router.post("/{portal_id}/invitations", status_code=201)
def create_portal_invitation(
    portal_id: str,
    data: PortalInvitationCreate,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    config = _config_or_404(session, ctx, portal_id)
    invitation, raw_token = service.create_invitation(
        session,
        ctx.org_id,
        config,
        email=data.email,
        name=data.name,
        company_name=data.company_name,
        created_by_id=ctx.user.id if ctx.user else None,
        expires_days=data.expires_days,
    )
    _audit(
        session,
        ctx,
        request,
        "portal_invitation_created",
        "portal_invitation",
        invitation.id,
        {"portal_id": config.id, "email": invitation.email},
    )
    session.commit()
    base = (settings.app_public_url or settings.public_base_url or "http://localhost:3000").rstrip("/")
    return {
        **service.serialize_invitation(invitation),
        "invite_token": raw_token,
        "invite_url": f"{base}/portals?invite={invitation.id}&token={raw_token}",
    }


@router.delete("/{portal_id}/invitations/{invitation_id}")
def revoke_portal_invitation(
    portal_id: str,
    invitation_id: str,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    config = _config_or_404(session, ctx, portal_id)
    invitation = session.get(service.PortalInvitation, invitation_id)
    if not invitation or invitation.portal_configuration_id != config.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found.")
    try:
        invitation = service.revoke_invitation(session, ctx.org_id, invitation_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    _audit(
        session,
        ctx,
        request,
        "portal_invitation_revoked",
        "portal_invitation",
        invitation.id,
    )
    session.commit()
    return service.serialize_invitation(invitation)


# -------------------------------- memberships -------------------------------


@router.post("/members/{membership_id}/revoke")
def revoke_portal_member(
    membership_id: str,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        membership = service.require_membership(session, ctx.org_id, membership_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    service.revoke_member(session, membership)
    _audit(
        session,
        ctx,
        request,
        "portal_member_revoked",
        "portal_membership",
        membership.id,
    )
    session.commit()
    return service.serialize_membership(membership)


@router.post("/members/{membership_id}/rotate-token")
def rotate_portal_member_token(
    membership_id: str,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        membership = service.require_membership(session, ctx.org_id, membership_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    membership, raw_token = service.rotate_member_token(session, membership)
    _audit(
        session,
        ctx,
        request,
        "portal_member_token_rotated",
        "portal_membership",
        membership.id,
    )
    session.commit()
    return {**service.serialize_membership(membership), "access_token": raw_token}


@router.get("/{portal_id}/members")
def list_portal_members(
    portal_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    config = _config_or_404(session, ctx, portal_id)
    return [service.serialize_membership(m) for m in service.list_members(session, ctx.org_id, config.id)]


@router.post("/{portal_id}/members", status_code=201)
def create_portal_member(
    portal_id: str,
    data: PortalMemberCreate,
    request: Request,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    config = _config_or_404(session, ctx, portal_id)
    try:
        membership, raw_token = service.add_member(
            session,
            ctx.org_id,
            config,
            email=data.email,
            display_name=data.display_name,
            company_name=data.company_name,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _audit(
        session,
        ctx,
        request,
        "portal_member_added",
        "portal_membership",
        membership.id,
        {"portal_id": config.id, "email": membership.email},
    )
    session.commit()
    base = (settings.app_public_url or settings.public_base_url or "http://localhost:3000").rstrip("/")
    return {
        **service.serialize_membership(membership),
        "access_token": raw_token,
        "portal_url": f"{base}/portals?access={raw_token}",
    }
