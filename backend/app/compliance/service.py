from datetime import datetime, timezone
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.compliance.models import CommunicationPreference, DsarRequest
from app.compliance.schemas import CommunicationPreferenceUpdate
from app.models import Contact, EmailMessage, Lead, Suppression


def process_dsar_export(db: Session, org_id: str, email: str, reason: str | None = None) -> DsarRequest:
    norm_email = email.lower().strip()

    # 1. Gather contacts
    contacts = list(
        db.scalars(
            select(Contact).where(Contact.organization_id == org_id, Contact.email == norm_email)
        ).all()
    )
    contact_data = [
        {"id": c.id, "name": c.name, "email": c.email, "title": c.title, "location": c.location}
        for c in contacts
    ]

    # 2. Gather leads
    leads = list(
        db.scalars(
            select(Lead).where(Lead.organization_id == org_id, Lead.email == norm_email)
        ).all()
    )
    lead_data = [
        {"id": l.id, "company_name": l.company_name, "domain": l.domain, "email": l.email}
        for l in leads
    ]

    from app.models import Enrollment

    # 3. Gather messages
    messages = list(
        db.scalars(
            select(EmailMessage)
            .join(Enrollment, EmailMessage.enrollment_id == Enrollment.id)
            .where(Enrollment.recipient == norm_email)
        ).all()
    )
    message_data = [
        {"id": m.id, "subject": m.subject, "status": m.status, "sent_at": str(m.sent_at)}
        for m in messages
    ]

    export_payload = {
        "export_date": datetime.now(timezone.utc).isoformat(),
        "subject_email": norm_email,
        "contacts": contact_data,
        "leads": lead_data,
        "messages": message_data,
    }

    dsar = DsarRequest(
        organization_id=org_id,
        request_type="export",
        subject_email=norm_email,
        status="completed",
        export_data=export_payload,
        audit_notes=reason or "DSAR Data Portability Export generated.",
    )
    db.add(dsar)
    db.flush()
    return dsar


def process_dsar_deletion(db: Session, org_id: str, email: str, reason: str | None = None) -> DsarRequest:
    norm_email = email.lower().strip()

    # 1. Enforce suppression record (invariant so no future emails are sent)
    supp = db.scalar(
        select(Suppression).where(Suppression.email == norm_email)
    )
    if not supp:
        supp = Suppression(
            email=norm_email,
            reason="dsar_gdpr_deletion",
        )
        db.add(supp)

    # 2. Anonymize Contacts
    contacts = list(
        db.scalars(
            select(Contact).where(Contact.organization_id == org_id, Contact.email == norm_email)
        ).all()
    )
    for c in contacts:
        c.name = "[GDPR Forgotten Subject]"
        c.email = f"anonymized_{uuid.uuid4().hex[:8]}@privacy.deleted"
        c.is_active = False

    # 3. Anonymize Leads
    leads = list(
        db.scalars(
            select(Lead).where(Lead.organization_id == org_id, Lead.email == norm_email)
        ).all()
    )
    for l in leads:
        l.email = None
        l.phone = None

    dsar = DsarRequest(
        organization_id=org_id,
        request_type="delete",
        subject_email=norm_email,
        status="completed",
        audit_notes=reason or "DSAR Right to be Forgotten deletion executed.",
    )
    db.add(dsar)
    db.flush()
    return dsar


def get_or_create_preference(db: Session, org_id: str, email: str) -> CommunicationPreference:
    norm_email = email.lower().strip()
    pref = db.scalar(
        select(CommunicationPreference).where(
            CommunicationPreference.organization_id == org_id,
            CommunicationPreference.email == norm_email,
        )
    )
    if not pref:
        pref = CommunicationPreference(
            organization_id=org_id,
            email=norm_email,
            token=uuid.uuid4().hex,
        )
        db.add(pref)
        db.flush()
    return pref


def update_preference_by_token(
    db: Session, token: str, payload: CommunicationPreferenceUpdate
) -> CommunicationPreference:
    pref = db.scalar(
        select(CommunicationPreference).where(CommunicationPreference.token == token)
    )
    if not pref:
        raise LookupError("Invalid preference token.")

    if payload.unsubscribed_all is not None:
        pref.unsubscribed_all = payload.unsubscribed_all
        if payload.unsubscribed_all:
            pref.marketing_emails = False
            pref.sales_outreach = False
            # Also add to suppression
            supp = db.scalar(
                select(Suppression).where(Suppression.email == pref.email)
            )
            if not supp:
                db.add(
                    Suppression(
                        email=pref.email,
                        reason="preference_center_opt_out",
                    )
                )

    if payload.marketing_emails is not None:
        pref.marketing_emails = payload.marketing_emails
    if payload.product_updates is not None:
        pref.product_updates = payload.product_updates
    if payload.sales_outreach is not None:
        pref.sales_outreach = payload.sales_outreach
    if payload.sms_alerts is not None:
        pref.sms_alerts = payload.sms_alerts

    db.flush()
    return pref
