"""Portal configuration, invitation, membership and public dashboard services."""

import hashlib
import secrets
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Lead
from app.portals.models import (
    VALID_COMPLIANCE_STATUSES,
    VALID_DEAL_STATUSES,
    VALID_PORTAL_TYPES,
    PartnerDealRegistration,
    PortalConfiguration,
    PortalInvitation,
    PortalMembership,
    VendorComplianceSubmission,
    now,
)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


# ------------------------------- serializers ------------------------------


def serialize_config(config: PortalConfiguration) -> dict:
    return {
        "id": config.id,
        "organization_id": config.organization_id,
        "portal_type": config.portal_type,
        "name": config.name,
        "slug": config.slug,
        "description": config.description,
        "welcome_message": config.welcome_message,
        "theme_color": config.theme_color,
        "is_active": config.is_active,
        "enabled_modules": config.enabled_modules or [],
        "custom_navigation": config.custom_navigation or [],
        "created_at": config.created_at,
        "updated_at": config.updated_at,
    }


def serialize_invitation(invitation: PortalInvitation) -> dict:
    return {
        "id": invitation.id,
        "portal_configuration_id": invitation.portal_configuration_id,
        "email": invitation.email,
        "name": invitation.name,
        "company_name": invitation.company_name,
        "portal_type": invitation.portal_type,
        "status": invitation.status,
        "expires_at": invitation.expires_at,
        "accepted_at": invitation.accepted_at,
        "accepted_membership_id": invitation.accepted_membership_id,
        "created_at": invitation.created_at,
    }


def serialize_membership(membership: PortalMembership) -> dict:
    return {
        "id": membership.id,
        "portal_configuration_id": membership.portal_configuration_id,
        "email": membership.email,
        "display_name": membership.display_name,
        "company_name": membership.company_name,
        "portal_type": membership.portal_type,
        "status": membership.status,
        "lead_id": membership.lead_id,
        "last_access_at": membership.last_access_at,
        "token_issued_at": membership.token_issued_at,
        "token_expires_at": membership.token_expires_at,
        "created_at": membership.created_at,
    }


def serialize_deal(deal: PartnerDealRegistration) -> dict:
    return {
        "id": deal.id,
        "portal_configuration_id": deal.portal_configuration_id,
        "membership_id": deal.membership_id,
        "company_name": deal.company_name,
        "contact_name": deal.contact_name,
        "contact_email": deal.contact_email,
        "contact_phone": deal.contact_phone,
        "deal_value_cents": deal.deal_value_cents,
        "currency": deal.currency,
        "status": deal.status,
        "notes": deal.notes,
        "expected_close_date": deal.expected_close_date,
        "lead_id": deal.lead_id,
        "review_note": deal.review_note,
        "reviewed_at": deal.reviewed_at,
        "created_at": deal.created_at,
        "updated_at": deal.updated_at,
    }


def serialize_compliance(submission: VendorComplianceSubmission) -> dict:
    return {
        "id": submission.id,
        "portal_configuration_id": submission.portal_configuration_id,
        "membership_id": submission.membership_id,
        "document_type": submission.document_type,
        "document_number": submission.document_number,
        "valid_until": submission.valid_until,
        "notes": submission.notes,
        "reference_url": submission.reference_url,
        "status": submission.status,
        "review_note": submission.review_note,
        "reviewed_at": submission.reviewed_at,
        "created_at": submission.created_at,
        "updated_at": submission.updated_at,
    }


# ------------------------------ configurations -----------------------------


def list_configs(
    session: Session, org_id: str, portal_type: str | None = None
) -> list[PortalConfiguration]:
    statement = select(PortalConfiguration).where(PortalConfiguration.organization_id == org_id)
    if portal_type:
        statement = statement.where(PortalConfiguration.portal_type == portal_type)
    return list(
        session.scalars(
            statement.order_by(PortalConfiguration.portal_type, PortalConfiguration.name)
        ).all()
    )


def get_config(session: Session, org_id: str, config_id: str) -> PortalConfiguration:
    config = session.get(PortalConfiguration, config_id)
    if not config or config.organization_id != org_id:
        raise LookupError("Portal configuration not found.")
    return config


def create_config(
    session: Session,
    org_id: str,
    *,
    created_by_id: str | None,
    portal_type: str,
    name: str,
    slug: str,
    description: str | None = None,
    welcome_message: str | None = None,
    theme_color: str | None = None,
    enabled_modules: list[str] | None = None,
    custom_navigation: list[dict] | None = None,
    is_active: bool = True,
) -> PortalConfiguration:
    if portal_type not in VALID_PORTAL_TYPES:
        raise ValueError(f"Unknown portal type '{portal_type}'.")
    existing = session.scalar(
        select(PortalConfiguration).where(
            PortalConfiguration.organization_id == org_id,
            PortalConfiguration.portal_type == portal_type,
            PortalConfiguration.slug == slug,
        )
    )
    if existing:
        raise ValueError("A portal with this type and slug already exists.")
    config = PortalConfiguration(
        organization_id=org_id,
        portal_type=portal_type,
        name=name.strip(),
        slug=slug.strip().lower(),
        description=description,
        welcome_message=welcome_message,
        theme_color=theme_color,
        is_active=is_active,
        enabled_modules=list(enabled_modules or []),
        custom_navigation=list(custom_navigation or []),
        created_by_id=created_by_id,
    )
    session.add(config)
    session.flush()
    return config


def update_config(session: Session, config: PortalConfiguration, values: dict) -> PortalConfiguration:
    for field in (
        "name",
        "description",
        "welcome_message",
        "theme_color",
        "enabled_modules",
        "custom_navigation",
        "is_active",
    ):
        if field in values and values[field] is not None:
            setattr(config, field, values[field])
    config.updated_at = now()
    session.flush()
    return config


def delete_config(session: Session, config: PortalConfiguration) -> None:
    session.delete(config)
    session.flush()


# ------------------------------ invitations --------------------------------


def create_invitation(
    session: Session,
    org_id: str,
    config: PortalConfiguration,
    *,
    email: str,
    name: str | None,
    company_name: str | None,
    created_by_id: str | None,
    expires_days: int = 14,
) -> tuple[PortalInvitation, str]:
    raw_token = new_token()
    invitation = PortalInvitation(
        organization_id=org_id,
        portal_configuration_id=config.id,
        email=email.strip().lower(),
        name=name,
        company_name=company_name,
        portal_type=config.portal_type,
        token_hash=hash_token(raw_token),
        expires_at=now() + timedelta(days=expires_days),
        created_by_id=created_by_id,
    )
    session.add(invitation)
    session.flush()
    return invitation, raw_token


def list_invitations(
    session: Session, org_id: str, config_id: str
) -> list[PortalInvitation]:
    return list(
        session.scalars(
            select(PortalInvitation)
            .where(
                PortalInvitation.organization_id == org_id,
                PortalInvitation.portal_configuration_id == config_id,
            )
            .order_by(PortalInvitation.created_at.desc())
        ).all()
    )


def revoke_invitation(session: Session, org_id: str, invitation_id: str) -> PortalInvitation:
    invitation = session.scalar(
        select(PortalInvitation).where(
            PortalInvitation.id == invitation_id,
            PortalInvitation.organization_id == org_id,
        )
    )
    if not invitation:
        raise LookupError("Invitation not found.")
    if invitation.status == "pending":
        invitation.status = "revoked"
        invitation.updated_at = now()
        session.flush()
    return invitation


def get_invitation_public(
    session: Session, invitation_id: str, raw_token: str
) -> tuple[PortalInvitation, PortalConfiguration]:
    invitation = session.get(PortalInvitation, invitation_id)
    if not invitation or not raw_token:
        raise LookupError("Invitation not found.")
    if not secrets.compare_digest(invitation.token_hash, hash_token(raw_token)):
        raise LookupError("Invitation not found.")
    if invitation.status == "revoked":
        raise ValueError("This invitation was revoked.")
    if invitation.status == "accepted":
        raise ValueError("This invitation has already been accepted.")
    if invitation.status == "pending" and _as_utc(invitation.expires_at) < now():
        invitation.status = "expired"
        session.flush()
        raise ValueError("This invitation has expired.")
    config = session.get(PortalConfiguration, invitation.portal_configuration_id)
    if not config or not config.is_active:
        raise ValueError("This portal is not active.")
    return invitation, config


def _find_lead_by_email(session: Session, org_id: str, email: str | None) -> str | None:
    if not email:
        return None
    lead = session.scalar(
        select(Lead).where(
            Lead.organization_id == org_id,
            func.lower(Lead.email) == email.strip().lower(),
            Lead.merged_into_id.is_(None),
        )
    )
    return lead.id if lead else None


def accept_invitation(
    session: Session,
    invitation_id: str,
    raw_token: str,
    *,
    display_name: str | None = None,
    company_name: str | None = None,
) -> tuple[PortalMembership, PortalConfiguration, str]:
    invitation, config = get_invitation_public(session, invitation_id, raw_token)
    access_token = new_token()
    membership = session.scalar(
        select(PortalMembership).where(
            PortalMembership.organization_id == invitation.organization_id,
            PortalMembership.portal_configuration_id == config.id,
            PortalMembership.email == invitation.email,
        )
    )
    if membership is None:
        membership = PortalMembership(
            organization_id=invitation.organization_id,
            portal_configuration_id=config.id,
            email=invitation.email,
            display_name=display_name or invitation.name,
            company_name=company_name or invitation.company_name,
            portal_type=config.portal_type,
            status="active",
            access_token_hash=hash_token(access_token),
            lead_id=_find_lead_by_email(session, invitation.organization_id, invitation.email),
        )
        session.add(membership)
        session.flush()
    else:
        membership.status = "active"
        membership.access_token_hash = hash_token(access_token)
        membership.token_issued_at = now()
        if display_name:
            membership.display_name = display_name
        if company_name:
            membership.company_name = company_name
    invitation.status = "accepted"
    invitation.accepted_at = now()
    invitation.accepted_membership_id = membership.id
    invitation.updated_at = now()
    session.flush()
    return membership, config, access_token


# ------------------------------- memberships --------------------------------


def add_member(
    session: Session,
    org_id: str,
    config: PortalConfiguration,
    *,
    email: str,
    display_name: str | None,
    company_name: str | None,
) -> tuple[PortalMembership, str]:
    email_clean = email.strip().lower()
    existing = session.scalar(
        select(PortalMembership).where(
            PortalMembership.organization_id == org_id,
            PortalMembership.portal_configuration_id == config.id,
            PortalMembership.email == email_clean,
        )
    )
    if existing:
        raise ValueError("This email is already a member of the portal.")
    access_token = new_token()
    membership = PortalMembership(
        organization_id=org_id,
        portal_configuration_id=config.id,
        email=email_clean,
        display_name=display_name,
        company_name=company_name,
        portal_type=config.portal_type,
        status="active",
        access_token_hash=hash_token(access_token),
        lead_id=_find_lead_by_email(session, org_id, email_clean),
    )
    session.add(membership)
    session.flush()
    return membership, access_token


def list_members(
    session: Session, org_id: str, config_id: str
) -> list[PortalMembership]:
    return list(
        session.scalars(
            select(PortalMembership)
            .where(
                PortalMembership.organization_id == org_id,
                PortalMembership.portal_configuration_id == config_id,
            )
            .order_by(PortalMembership.created_at.desc())
        ).all()
    )


def require_membership(session: Session, org_id: str, membership_id: str) -> PortalMembership:
    membership = session.get(PortalMembership, membership_id)
    if not membership or membership.organization_id != org_id:
        raise LookupError("Portal member not found.")
    return membership


def revoke_member(session: Session, membership: PortalMembership) -> PortalMembership:
    membership.status = "revoked"
    membership.updated_at = now()
    session.flush()
    return membership


def rotate_member_token(session: Session, membership: PortalMembership) -> tuple[PortalMembership, str]:
    access_token = new_token()
    membership.access_token_hash = hash_token(access_token)
    membership.token_issued_at = now()
    membership.status = "active"
    membership.updated_at = now()
    session.flush()
    return membership, access_token


def resolve_membership_by_token(session: Session, raw_token: str) -> PortalMembership:
    if not raw_token or len(raw_token) < 10:
        raise LookupError("Portal access link is invalid.")
    membership = session.scalar(
        select(PortalMembership).where(PortalMembership.access_token_hash == hash_token(raw_token))
    )
    if not membership:
        raise LookupError("Portal access link is invalid.")
    if membership.status != "active":
        raise ValueError("This portal membership is not active.")
    if membership.token_expires_at and _as_utc(membership.token_expires_at) < now():
        raise ValueError("This portal access link has expired.")
    membership.last_access_at = now()
    session.flush()
    return membership


# ------------------------------ portal views --------------------------------


def _customer_payload(session: Session, membership: PortalMembership) -> dict:
    from app.commerce.models import Invoice
    from app.customers.models import SupportTicket
    from app.projects.models import Project

    org_id = membership.organization_id
    email = membership.email.lower()
    tickets = list(
        session.scalars(
            select(SupportTicket)
            .where(
                SupportTicket.organization_id == org_id,
                func.lower(SupportTicket.contact_email) == email,
            )
            .order_by(SupportTicket.created_at.desc())
            .limit(25)
        ).all()
    )
    invoices = list(
        session.scalars(
            select(Invoice)
            .where(
                Invoice.organization_id == org_id,
                func.lower(Invoice.customer_email) == email,
            )
            .order_by(Invoice.created_at.desc())
            .limit(25)
        ).all()
    )
    projects = list(
        session.scalars(
            select(Project)
            .where(
                Project.organization_id == org_id,
                func.lower(Project.client_email) == email,
            )
            .order_by(Project.created_at.desc())
            .limit(25)
        ).all()
    )
    return {
        "tickets": [
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "subject": t.subject,
                "status": t.status,
                "priority": t.priority,
                "created_at": t.created_at,
            }
            for t in tickets
        ],
        "invoices": [
            {
                "id": i.id,
                "invoice_number": i.invoice_number,
                "total_amount": i.total_amount,
                "currency": i.currency,
                "status": i.status,
                "created_at": i.created_at,
            }
            for i in invoices
        ],
        "projects": [
            {
                "id": p.id,
                "name": p.name,
                "status": p.status,
                "budget": p.budget,
                "currency": p.currency,
                "target_end_date": p.target_end_date,
            }
            for p in projects
        ],
        "summary": {
            "tickets": len(tickets),
            "open_tickets": sum(1 for t in tickets if t.status not in ("resolved", "closed")),
            "invoices": len(invoices),
            "unpaid_invoices": sum(1 for i in invoices if i.status != "paid"),
            "projects": len(projects),
        },
    }


def _partner_payload(session: Session, membership: PortalMembership) -> dict:
    deals = list(
        session.scalars(
            select(PartnerDealRegistration)
            .where(
                PartnerDealRegistration.organization_id == membership.organization_id,
                (
                    (PartnerDealRegistration.membership_id == membership.id)
                    | (func.lower(PartnerDealRegistration.contact_email) == membership.email.lower())
                ),
            )
            .order_by(PartnerDealRegistration.created_at.desc())
            .limit(50)
        ).all()
    )
    by_status: dict[str, int] = {}
    for deal in deals:
        by_status[deal.status] = by_status.get(deal.status, 0) + 1
    return {
        "deals": [serialize_deal(deal) for deal in deals],
        "summary": {
            "total_deals": len(deals),
            "by_status": by_status,
            "pipeline_value_cents": sum(
                d.deal_value_cents
                for d in deals
                if d.status not in ("rejected", "closed_lost")
            ),
        },
    }


def _vendor_payload(session: Session, membership: PortalMembership) -> dict:
    submissions = list(
        session.scalars(
            select(VendorComplianceSubmission)
            .where(
                VendorComplianceSubmission.organization_id == membership.organization_id,
                VendorComplianceSubmission.membership_id == membership.id,
            )
            .order_by(VendorComplianceSubmission.created_at.desc())
            .limit(50)
        ).all()
    )
    by_status: dict[str, int] = {}
    for item in submissions:
        by_status[item.status] = by_status.get(item.status, 0) + 1
    return {
        "compliance_submissions": [serialize_compliance(item) for item in submissions],
        "summary": {
            "total_submissions": len(submissions),
            "by_status": by_status,
        },
    }


def build_dashboard(session: Session, membership: PortalMembership) -> dict:
    config = session.get(PortalConfiguration, membership.portal_configuration_id)
    if not config or not config.is_active:
        raise ValueError("This portal is not active.")
    payload: dict = {
        "portal": serialize_config(config),
        "membership": serialize_membership(membership),
    }
    if membership.portal_type == "customer":
        payload.update(_customer_payload(session, membership))
    elif membership.portal_type == "partner":
        payload.update(_partner_payload(session, membership))
    elif membership.portal_type == "vendor":
        payload.update(_vendor_payload(session, membership))
    return payload


def admin_dashboard(session: Session, org_id: str, config: PortalConfiguration) -> dict:
    members = list_members(session, org_id, config.id)
    invitations = list_invitations(session, org_id, config.id)
    summary = {
        "active_members": sum(1 for m in members if m.status == "active"),
        "total_members": len(members),
        "pending_invitations": sum(1 for i in invitations if i.status == "pending"),
    }
    extra: dict = {}
    if config.portal_type == "partner":
        deals = list_deals(session, org_id, portal_configuration_id=config.id)
        by_status: dict[str, int] = {}
        for deal in deals:
            by_status[deal.status] = by_status.get(deal.status, 0) + 1
        extra = {
            "recent_deals": [serialize_deal(d) for d in deals[:10]],
            "deal_counts": by_status,
            "pipeline_value_cents": sum(
                d.deal_value_cents for d in deals if d.status not in ("rejected", "closed_lost")
            ),
        }
    elif config.portal_type == "vendor":
        submissions = list_compliance_submissions(session, org_id, portal_configuration_id=config.id)
        by_status = {}
        for item in submissions:
            by_status[item.status] = by_status.get(item.status, 0) + 1
        extra = {
            "recent_compliance": [serialize_compliance(s) for s in submissions[:10]],
            "compliance_counts": by_status,
        }
    else:
        from app.customers.models import SupportTicket

        emails = [m.email.lower() for m in members]
        tickets = []
        if emails:
            tickets = list(
                session.scalars(
                    select(SupportTicket)
                    .where(
                        SupportTicket.organization_id == org_id,
                        func.lower(SupportTicket.contact_email).in_(emails),
                    )
                    .order_by(SupportTicket.created_at.desc())
                    .limit(10)
                ).all()
            )
        extra = {
            "recent_tickets": [
                {
                    "id": t.id,
                    "ticket_number": t.ticket_number,
                    "subject": t.subject,
                    "status": t.status,
                    "priority": t.priority,
                    "contact_email": t.contact_email,
                    "created_at": t.created_at,
                }
                for t in tickets
            ],
            "ticket_count": len(tickets),
        }
    return {
        "portal": serialize_config(config),
        "summary": summary,
        **extra,
    }


# -------------------------- public portal actions ---------------------------


def create_public_ticket(
    session: Session, membership: PortalMembership, data: dict
) -> dict:
    from app.customers.schemas import TicketCreate
    from app.customers.service import create_ticket

    if membership.portal_type != "customer":
        raise ValueError("Ticket submission is available only on customer portals.")
    ticket = create_ticket(
        session,
        membership.organization_id,
        TicketCreate(
            lead_id=membership.lead_id,
            contact_email=membership.email,
            contact_name=membership.display_name or data.get("contact_name"),
            subject=data["subject"],
            description=data["description"],
            priority=data.get("priority", "medium"),
            category=data.get("category", "technical"),
            product_affected=data.get("product_affected"),
        ),
    )
    return {
        "id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "subject": ticket.subject,
        "status": ticket.status,
        "priority": ticket.priority,
        "created_at": ticket.created_at,
    }


def create_partner_deal(
    session: Session, membership: PortalMembership, data: dict
) -> PartnerDealRegistration:
    if membership.portal_type != "partner":
        raise ValueError("Deal registration is available only on partner portals.")
    deal = PartnerDealRegistration(
        organization_id=membership.organization_id,
        portal_configuration_id=membership.portal_configuration_id,
        membership_id=membership.id,
        company_name=data["company_name"].strip(),
        contact_name=data.get("contact_name") or membership.display_name,
        contact_email=(data.get("contact_email") or membership.email).strip().lower(),
        contact_phone=data.get("contact_phone"),
        deal_value_cents=int(data.get("deal_value_cents") or 0),
        currency=(data.get("currency") or "INR").upper()[:3],
        notes=data.get("notes"),
        expected_close_date=data.get("expected_close_date"),
        status="submitted",
    )
    session.add(deal)
    session.flush()
    return deal


def create_vendor_compliance(
    session: Session, membership: PortalMembership, data: dict
) -> VendorComplianceSubmission:
    if membership.portal_type != "vendor":
        raise ValueError("Compliance submission is available only on vendor portals.")
    submission = VendorComplianceSubmission(
        organization_id=membership.organization_id,
        portal_configuration_id=membership.portal_configuration_id,
        membership_id=membership.id,
        document_type=(data.get("document_type") or "other").strip()[:40],
        document_number=data.get("document_number"),
        valid_until=data.get("valid_until"),
        notes=data.get("notes"),
        reference_url=data.get("reference_url"),
        status="submitted",
    )
    session.add(submission)
    session.flush()
    return submission


# ------------------------------- admin lists --------------------------------


def list_deals(
    session: Session,
    org_id: str,
    *,
    portal_configuration_id: str | None = None,
    deal_status: str | None = None,
    limit: int = 200,
) -> list[PartnerDealRegistration]:
    statement = select(PartnerDealRegistration).where(
        PartnerDealRegistration.organization_id == org_id
    )
    if portal_configuration_id:
        statement = statement.where(
            PartnerDealRegistration.portal_configuration_id == portal_configuration_id
        )
    if deal_status:
        statement = statement.where(PartnerDealRegistration.status == deal_status)
    return list(
        session.scalars(
            statement.order_by(PartnerDealRegistration.created_at.desc()).limit(limit)
        ).all()
    )


def list_compliance_submissions(
    session: Session,
    org_id: str,
    *,
    portal_configuration_id: str | None = None,
    submission_status: str | None = None,
    limit: int = 200,
) -> list[VendorComplianceSubmission]:
    statement = select(VendorComplianceSubmission).where(
        VendorComplianceSubmission.organization_id == org_id
    )
    if portal_configuration_id:
        statement = statement.where(
            VendorComplianceSubmission.portal_configuration_id == portal_configuration_id
        )
    if submission_status:
        statement = statement.where(VendorComplianceSubmission.status == submission_status)
    return list(
        session.scalars(
            statement.order_by(VendorComplianceSubmission.created_at.desc()).limit(limit)
        ).all()
    )


def review_deal(
    session: Session,
    org_id: str,
    deal_id: str,
    *,
    status: str,
    review_note: str | None,
    reviewer_id: str | None,
) -> PartnerDealRegistration:
    if status not in VALID_DEAL_STATUSES:
        raise ValueError(f"Unknown deal status '{status}'.")
    deal = session.scalar(
        select(PartnerDealRegistration).where(
            PartnerDealRegistration.id == deal_id,
            PartnerDealRegistration.organization_id == org_id,
        )
    )
    if not deal:
        raise LookupError("Deal registration not found.")
    deal.status = status
    deal.review_note = review_note
    deal.reviewed_by_id = reviewer_id
    deal.reviewed_at = now()
    if status == "approved" and not deal.lead_id:
        lead = Lead(
            organization_id=org_id,
            company_name=deal.company_name,
            company_key=deal.company_name.strip().casefold(),
            email=deal.contact_email,
            phone=deal.contact_phone,
            designation=deal.contact_name,
            source="partner_portal",
            source_detail="Partner deal registration",
            lifecycle_stage="lead",
            remarks=deal.notes,
        )
        session.add(lead)
        session.flush()
        deal.lead_id = lead.id
    deal.updated_at = now()
    session.flush()
    return deal


def review_compliance(
    session: Session,
    org_id: str,
    submission_id: str,
    *,
    status: str,
    review_note: str | None,
    reviewer_id: str | None,
) -> VendorComplianceSubmission:
    if status not in VALID_COMPLIANCE_STATUSES:
        raise ValueError(f"Unknown compliance status '{status}'.")
    submission = session.scalar(
        select(VendorComplianceSubmission).where(
            VendorComplianceSubmission.id == submission_id,
            VendorComplianceSubmission.organization_id == org_id,
        )
    )
    if not submission:
        raise LookupError("Compliance submission not found.")
    submission.status = status
    submission.review_note = review_note
    submission.reviewed_by_id = reviewer_id
    submission.reviewed_at = now()
    submission.updated_at = now()
    session.flush()
    return submission
