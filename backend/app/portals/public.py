"""Public portal endpoints authenticated by invitation or membership access tokens."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.models import AuditLog
from app.database import get_db
from app.portals import service
from app.portals.schemas import (
    PortalAcceptRequest,
    PublicPartnerDealCreate,
    PublicPortalTicketCreate,
    PublicVendorComplianceCreate,
)

public_router = APIRouter(prefix="/public/portals", tags=["Portals Public"])


def _membership_or_error(session: Session, access_token: str):
    try:
        return service.resolve_membership_by_token(session, access_token)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc


def _public_audit(session: Session, organization_id: str, action: str, resource_type: str, resource_id: str, details: dict | None = None) -> None:
    session.add(
        AuditLog(
            organization_id=organization_id,
            user_id=None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details or {},
        )
    )


@public_router.get("/invitations/{invitation_id}")
def get_public_invitation(
    invitation_id: str,
    token: str = Query(min_length=10, max_length=500),
    session: Session = Depends(get_db),
):
    try:
        invitation, config = service.get_invitation_public(session, invitation_id, token)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    session.commit()
    return {
        "invitation_id": invitation.id,
        "email": invitation.email,
        "name": invitation.name,
        "company_name": invitation.company_name,
        "portal": {
            "id": config.id,
            "name": config.name,
            "portal_type": config.portal_type,
            "welcome_message": config.welcome_message,
            "theme_color": config.theme_color,
        },
        "expires_at": invitation.expires_at,
    }


@public_router.post("/invitations/{invitation_id}/accept", status_code=201)
def accept_public_invitation(
    invitation_id: str,
    data: PortalAcceptRequest,
    session: Session = Depends(get_db),
):
    try:
        membership, config, access_token = service.accept_invitation(
            session,
            invitation_id,
            data.token,
            display_name=data.display_name,
            company_name=data.company_name,
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    _public_audit(
        session,
        membership.organization_id,
        "portal_invitation_accepted",
        "portal_membership",
        membership.id,
        {"portal_id": config.id, "email": membership.email},
    )
    session.commit()
    return {
        "membership": service.serialize_membership(membership),
        "portal": service.serialize_config(config),
        "access_token": access_token,
    }


@public_router.get("/access/{access_token}")
def get_public_portal_dashboard(
    access_token: str,
    session: Session = Depends(get_db),
):
    membership = _membership_or_error(session, access_token)
    try:
        payload = service.build_dashboard(session, membership)
    except ValueError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    session.commit()
    return payload


@public_router.post("/access/{access_token}/tickets", status_code=201)
def submit_public_portal_ticket(
    access_token: str,
    data: PublicPortalTicketCreate,
    session: Session = Depends(get_db),
):
    membership = _membership_or_error(session, access_token)
    try:
        ticket = service.create_public_ticket(session, membership, data.model_dump())
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _public_audit(
        session,
        membership.organization_id,
        "portal_ticket_submitted",
        "support_ticket",
        ticket["id"],
        {"portal_membership_id": membership.id},
    )
    session.commit()
    return ticket


@public_router.post("/access/{access_token}/deals", status_code=201)
def submit_public_partner_deal(
    access_token: str,
    data: PublicPartnerDealCreate,
    session: Session = Depends(get_db),
):
    membership = _membership_or_error(session, access_token)
    try:
        deal = service.create_partner_deal(session, membership, data.model_dump())
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _public_audit(
        session,
        membership.organization_id,
        "portal_deal_submitted",
        "partner_deal",
        deal.id,
        {"portal_membership_id": membership.id},
    )
    session.commit()
    return service.serialize_deal(deal)


@public_router.post("/access/{access_token}/compliance", status_code=201)
def submit_public_vendor_compliance(
    access_token: str,
    data: PublicVendorComplianceCreate,
    session: Session = Depends(get_db),
):
    membership = _membership_or_error(session, access_token)
    try:
        submission = service.create_vendor_compliance(session, membership, data.model_dump())
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    _public_audit(
        session,
        membership.organization_id,
        "portal_compliance_submitted",
        "vendor_compliance",
        submission.id,
        {"portal_membership_id": membership.id},
    )
    session.commit()
    return service.serialize_compliance(submission)
