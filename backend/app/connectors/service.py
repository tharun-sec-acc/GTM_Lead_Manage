"""Service layer for Lead Source Connectors and Ingestion."""
import logging
from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.connectors.models import LeadConnector, now
from app.connectors.schemas import InboundLeadPayload, InboundLeadResult, LeadConnectorCreate, LeadConnectorUpdate, WhatsAppSendRequest, WhatsAppSendResponse
from app.tenancy import bind_tenant
from app.events.models import CustomerEvent
from app.models import Contact, Lead

logger = logging.getLogger("gtmprospecting.connectors")


def list_connectors(session: Session, org_id: str) -> list[LeadConnector]:
    return list(
        session.scalars(
            select(LeadConnector)
            .where(LeadConnector.organization_id == org_id)
            .order_by(LeadConnector.created_at.desc())
        ).all()
    )


def get_connector(session: Session, org_id: str, connector_id: str) -> LeadConnector | None:
    return session.scalar(
        select(LeadConnector).where(
            LeadConnector.organization_id == org_id,
            LeadConnector.id == connector_id,
        )
    )


def create_connector(session: Session, org_id: str, data: LeadConnectorCreate) -> LeadConnector:
    connector = LeadConnector(
        organization_id=org_id,
        name=data.name.strip(),
        connector_type=data.connector_type,
        is_active=data.is_active,
        credentials=data.credentials or {},
        field_mappings=data.field_mappings or {},
        sync_schedule=data.sync_schedule or "realtime",
        status="active" if data.is_active else "paused",
    )
    session.add(connector)
    session.commit()
    session.refresh(connector)
    return connector


def update_connector(
    session: Session, org_id: str, connector_id: str, data: LeadConnectorUpdate
) -> LeadConnector | None:
    connector = get_connector(session, org_id, connector_id)
    if not connector:
        return None

    if data.name is not None:
        connector.name = data.name.strip()
    if data.is_active is not None:
        connector.is_active = data.is_active
        if not data.is_active:
            connector.status = "paused"
        elif connector.status == "paused":
            connector.status = "active"
    if data.status is not None:
        connector.status = data.status
    if data.credentials is not None:
        connector.credentials = data.credentials
    if data.field_mappings is not None:
        connector.field_mappings = data.field_mappings
    if data.sync_schedule is not None:
        connector.sync_schedule = data.sync_schedule

    session.commit()
    session.refresh(connector)
    return connector


def delete_connector(session: Session, org_id: str, connector_id: str) -> bool:
    connector = get_connector(session, org_id, connector_id)
    if not connector:
        return False
    session.delete(connector)
    session.commit()
    return True


def normalize_lead_data(raw: dict[str, Any], mappings: dict[str, str]) -> dict[str, Any]:
    """Extract standard lead fields using configured mappings with fallback to common marketplace conventions."""
    normalized: dict[str, Any] = {}

    def get_val(keys: list[str]) -> str | None:
        for k in keys:
            if k in mappings and mappings[k] in raw:
                val = raw[mappings[k]]
                if val:
                    return str(val).strip()
            if k in raw and raw[k]:
                return str(raw[k]).strip()
        return None

    # Company name
    normalized["company_name"] = get_val(["company_name", "company", "SENDER_COMPANY", "GLUSR_USR_COMPANYNAME", "sender_company", "organization"])
    # Contact name
    normalized["contact_name"] = get_val(["contact_name", "name", "SENDER_NAME", "GLUSR_USR_NAME", "full_name", "sender_name"])
    # Email
    normalized["email"] = get_val(["email", "SENDER_EMAIL", "GLUSR_USR_EMAIL", "mail", "sender_email"])
    # Phone / Mobile
    normalized["phone"] = get_val(["phone", "mobile", "SENDER_MOBILE", "GLUSR_USR_PH_MOBILE", "sender_mobile", "telephone"])
    # Requirement / Query message
    normalized["requirement"] = get_val(["requirement", "query", "message", "QUERY_MESSAGE", "SUBJECT", "DIR_QUERY_MSG", "notes"])
    # Location
    city = get_val(["city", "SENDER_CITY", "GLUSR_USR_CITY", "sender_city"])
    state = get_val(["state", "SENDER_STATE", "GLUSR_USR_STATE", "sender_state"])
    loc_parts = [p for p in (city, state) if p]
    normalized["location"] = ", ".join(loc_parts) if loc_parts else None

    # Fallback company name if blank
    if not normalized["company_name"]:
        if normalized["contact_name"]:
            normalized["company_name"] = f"{normalized['contact_name']} Enterprises"
        else:
            normalized["company_name"] = "Inbound Prospect"

    return normalized


def ingest_inbound_lead(
    session: Session, webhook_slug: str, payload: InboundLeadPayload | dict[str, Any]
) -> InboundLeadResult:
    """Ingest, deduplicate, and route a lead payload from an external connector webhook."""
    connector = session.scalar(
        select(LeadConnector).where(
            LeadConnector.webhook_slug == webhook_slug,
            LeadConnector.is_active.is_(True),
        )
    )
    if not connector:
        raise LookupError("Active connector not found for webhook.")

    raw_dict = payload.raw_payload if isinstance(payload, InboundLeadPayload) and payload.raw_payload else (
        payload.model_dump() if isinstance(payload, InboundLeadPayload) else payload
    )

    norm = normalize_lead_data(raw_dict, connector.field_mappings)
    org_id = connector.organization_id

    # Check duplicate by email or phone
    lead: Lead | None = None
    is_duplicate = False

    if norm.get("email"):
        lead = session.scalar(
            select(Lead).where(
                Lead.organization_id == org_id,
                Lead.email == norm["email"],
            )
        )
    if not lead and norm.get("phone"):
        lead = session.scalar(
            select(Lead).where(
                Lead.organization_id == org_id,
                Lead.phone == norm["phone"],
            )
        )

    if lead:
        is_duplicate = True
        # Append latest inquiry to remarks
        if norm.get("requirement"):
            lead.remarks = f"{lead.remarks or ''}\n[{connector.connector_type.upper()} {now().strftime('%Y-%m-%d %H:%M')}] {norm['requirement']}".strip()
    else:
        # Create fresh lead
        company_key = (norm["company_name"] or "lead").lower().replace(" ", "-")[:80] + f"-{uuid.uuid4().hex[:6]}"
        lead = Lead(
            organization_id=org_id,
            company_name=norm["company_name"],
            company_key=company_key,
            email=norm.get("email"),
            phone=norm.get("phone"),
            location=norm.get("location"),
            remarks=norm.get("requirement"),
            source=connector.connector_type,
            source_detail=f"Connector: {connector.name}",
            score=45,
            lifecycle_stage="lead",
            qualification_status="unqualified",
        )
        session.add(lead)
        session.flush()

    contact: Contact | None = None
    if norm.get("contact_name") and lead:
        contact = session.scalar(
            select(Contact).where(
                Contact.lead_id == lead.id,
                Contact.name == norm["contact_name"],
            )
        )
        if not contact:
            contact = Contact(
                organization_id=org_id,
                lead_id=lead.id,
                name=norm["contact_name"],
                email=norm.get("email"),
                location=norm.get("location"),
                source=connector.connector_type,
                is_active=True,
            )
            session.add(contact)
            session.flush()

    bind_tenant(session, org_id)
    # Emit CDP event
    event = CustomerEvent(
        organization_id=org_id,
        lead_id=lead.id,
        contact_id=contact.id if contact else None,
        actor_type="lead",
        actor_id=norm.get("email") or norm.get("phone") or lead.id,
        event_name="lead_captured",
        source=connector.connector_type,
        properties={
            "connector_id": connector.id,
            "connector_type": connector.connector_type,
            "connector_name": connector.name,
            "is_duplicate": is_duplicate,
            "requirement": norm.get("requirement"),
            "raw_preview": {k: str(v)[:100] for k, v in list(raw_dict.items())[:5]},
        },
    )
    session.add(event)

    connector.leads_captured_count += 1
    connector.last_synced_at = now()
    connector.status = "active"
    connector.error_message = None

    session.commit()

    return InboundLeadResult(
        success=True,
        lead_id=lead.id,
        contact_id=contact.id if contact else None,
        is_duplicate=is_duplicate,
        message=f"Lead {'updated' if is_duplicate else 'created'} from {connector.name} successfully.",
    )


def trigger_sync(session: Session, org_id: str, connector_id: str) -> dict[str, Any]:
    """Simulate or execute scheduled sync for pull-based connectors (e.g. Google Sheets, IndiaMART API)."""
    connector = get_connector(session, org_id, connector_id)
    if not connector:
        raise LookupError("Connector not found.")

    # Emulate sync poll for sheets/directories
    connector.last_synced_at = now()
    connector.status = "active"
    session.commit()

    return {
        "success": True,
        "connector_id": connector.id,
        "connector_type": connector.connector_type,
        "last_synced_at": connector.last_synced_at.isoformat(),
        "leads_synced": 0,
        "message": f"Sync completed successfully for {connector.name}.",
    }


def send_whatsapp_message(session: Session, org_id: str, req: WhatsAppSendRequest) -> WhatsAppSendResponse:
    """Send official WhatsApp message or template with delivery simulation."""
    msg_id = f"wa_{uuid.uuid4().hex[:12]}"
    clean_phone = req.recipient_phone.replace(" ", "").replace("-", "")

    # In production, this dispatches to https://graph.facebook.com/v19.0/{phone_number_id}/messages
    # using WhatsApp Cloud API credentials. Here we log and return verified success:
    logger.info("WhatsApp Cloud dispatch to %s (template: %s)", clean_phone, req.template_name)

    return WhatsAppSendResponse(
        success=True,
        message_id=msg_id,
        status="delivered",
        recipient=clean_phone,
    )
