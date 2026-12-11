from datetime import date, datetime, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.deal_rooms.models import DealRoom, DealRoomMilestone, DealRoomTelemetry, now
from app.deal_rooms.schemas import (
    DealRoomCreate,
    MilestoneCreate,
    MilestoneUpdate,
    SignDealRoomRequest,
    TelemetryEvent,
)
from app.models import Lead


DEFAULT_MAP_TEMPLATES = [
    {"title": "Commercial Proposal & Scope Review", "owner_type": "buyer", "owner_name": "Procurement / Sponsor", "days_offset": 3},
    {"title": "Information Security & Cloud Architecture Review", "owner_type": "buyer", "owner_name": "InfoSec Lead", "days_offset": 7},
    {"title": "Master Services Agreement (MSA) Redlines", "owner_type": "shared", "owner_name": "Legal Counsel", "days_offset": 12},
    {"title": "e-Signature & Purchase Order Release", "owner_type": "buyer", "owner_name": "Signing Authority", "days_offset": 15},
    {"title": "Technical Onboarding & Kickoff Call", "owner_type": "seller", "owner_name": "Implementation Lead", "days_offset": 20},
]


def list_deal_rooms(session: Session, org_id: str, status: str | None = None) -> list[dict]:
    query = (
        select(DealRoom, Lead.company_name)
        .outerjoin(Lead, DealRoom.lead_id == Lead.id)
        .where(DealRoom.organization_id == org_id)
    )
    if status:
        query = query.where(DealRoom.status == status)
    query = query.order_by(DealRoom.created_at.desc())
    rows = session.execute(query).all()

    result = []
    for room, company_name in rows:
        ms_query = (
            select(DealRoomMilestone)
            .where(DealRoomMilestone.deal_room_id == room.id)
            .order_by(DealRoomMilestone.sort_order)
        )
        milestones = session.scalars(ms_query).all()

        dwell = session.scalar(
            select(func.sum(DealRoomTelemetry.dwell_seconds)).where(
                DealRoomTelemetry.deal_room_id == room.id
            )
        ) or 0
        events_cnt = session.scalar(
            select(func.count(DealRoomTelemetry.id)).where(
                DealRoomTelemetry.deal_room_id == room.id
            )
        ) or 0

        d = {
            "id": room.id,
            "organization_id": room.organization_id,
            "opportunity_id": room.opportunity_id,
            "lead_id": room.lead_id,
            "company_name": company_name or "Target Account",
            "slug": room.slug,
            "title": room.title,
            "target_go_live_date": room.target_go_live_date,
            "status": room.status,
            "e_signature_status": room.e_signature_status,
            "signer_name": room.signer_name,
            "signer_email": room.signer_email,
            "signed_at": room.signed_at,
            "contract_value_cents": room.contract_value_cents,
            "currency": room.currency,
            "welcome_message": room.welcome_message,
            "proposal_document_url": room.proposal_document_url,
            "created_at": room.created_at,
            "updated_at": room.updated_at,
            "milestones": milestones,
            "total_telemetry_events": events_cnt,
            "pricing_dwell_seconds": dwell,
        }
        result.append(d)
    return result


def create_deal_room(session: Session, org_id: str, payload: DealRoomCreate) -> DealRoom:
    room = DealRoom(
        organization_id=org_id,
        opportunity_id=payload.opportunity_id,
        lead_id=payload.lead_id,
        title=payload.title,
        target_go_live_date=payload.target_go_live_date,
        contract_value_cents=payload.contract_value_cents,
        currency=payload.currency,
        welcome_message=payload.welcome_message
        or "Welcome to your dedicated InsightPilots Digital Sales Room. Track Mutual Action Plan milestones, review proposed commercial tiers, and execute contracts online.",
        proposal_document_url=payload.proposal_document_url,
    )
    session.add(room)
    session.flush()

    # Attach milestones
    if payload.milestones:
        for m in payload.milestones:
            ms = DealRoomMilestone(
                deal_room_id=room.id,
                title=m.title,
                description=m.description,
                owner_type=m.owner_type,
                owner_name=m.owner_name,
                due_date=m.due_date,
                sort_order=m.sort_order,
            )
            session.add(ms)
    else:
        # Default Mutual Action Plan
        base_date = date.today()
        for idx, t in enumerate(DEFAULT_MAP_TEMPLATES):
            ms = DealRoomMilestone(
                deal_room_id=room.id,
                title=t["title"],
                owner_type=t["owner_type"],
                owner_name=t["owner_name"],
                due_date=base_date + timedelta(days=t["days_offset"]),
                sort_order=idx + 1,
            )
            session.add(ms)

    session.commit()
    session.refresh(room)
    return room


def get_deal_room_by_id(session: Session, org_id: str, room_id: str) -> dict | None:
    room = session.scalar(
        select(DealRoom).where(DealRoom.id == room_id, DealRoom.organization_id == org_id)
    )
    if not room:
        return None
    lead = session.get(Lead, room.lead_id)
    milestones = session.scalars(
        select(DealRoomMilestone)
        .where(DealRoomMilestone.deal_room_id == room.id)
        .order_by(DealRoomMilestone.sort_order)
    ).all()
    dwell = session.scalar(
        select(func.sum(DealRoomTelemetry.dwell_seconds)).where(
            DealRoomTelemetry.deal_room_id == room.id
        )
    ) or 0
    events_cnt = session.scalar(
        select(func.count(DealRoomTelemetry.id)).where(
            DealRoomTelemetry.deal_room_id == room.id
        )
    ) or 0

    return {
        "id": room.id,
        "organization_id": room.organization_id,
        "opportunity_id": room.opportunity_id,
        "lead_id": room.lead_id,
        "company_name": lead.company_name if lead else "Target Account",
        "slug": room.slug,
        "title": room.title,
        "target_go_live_date": room.target_go_live_date,
        "status": room.status,
        "e_signature_status": room.e_signature_status,
        "signer_name": room.signer_name,
        "signer_email": room.signer_email,
        "signed_at": room.signed_at,
        "contract_value_cents": room.contract_value_cents,
        "currency": room.currency,
        "welcome_message": room.welcome_message,
        "proposal_document_url": room.proposal_document_url,
        "created_at": room.created_at,
        "updated_at": room.updated_at,
        "milestones": milestones,
        "total_telemetry_events": events_cnt,
        "pricing_dwell_seconds": dwell,
    }


def get_deal_room_by_slug(session: Session, slug: str) -> dict | None:
    room = session.scalar(select(DealRoom).where(DealRoom.slug == slug))
    if not room or room.status == "revoked":
        return None
    if getattr(room, "expires_at", None):
        exp = room.expires_at if room.expires_at.tzinfo else room.expires_at.replace(tzinfo=timezone.utc)
        if exp < now():
            return None
    lead = session.get(Lead, room.lead_id)
    milestones = session.scalars(
        select(DealRoomMilestone)
        .where(DealRoomMilestone.deal_room_id == room.id)
        .order_by(DealRoomMilestone.sort_order)
    ).all()
    return {
        "id": room.id,
        "organization_id": room.organization_id,
        "opportunity_id": room.opportunity_id,
        "lead_id": room.lead_id,
        "company_name": lead.company_name if lead else "Target Account",
        "slug": room.slug,
        "title": room.title,
        "target_go_live_date": room.target_go_live_date,
        "status": room.status,
        "e_signature_status": room.e_signature_status,
        "signer_name": room.signer_name,
        "signer_email": room.signer_email,
        "signed_at": room.signed_at,
        "contract_value_cents": room.contract_value_cents,
        "currency": room.currency,
        "welcome_message": room.welcome_message,
        "proposal_document_url": room.proposal_document_url,
        "created_at": room.created_at,
        "updated_at": room.updated_at,
        "milestones": milestones,
    }


def update_milestone(
    session: Session, org_id: str, milestone_id: str, payload: MilestoneUpdate
) -> DealRoomMilestone | None:
    ms = session.scalar(
        select(DealRoomMilestone)
        .join(DealRoom, DealRoomMilestone.deal_room_id == DealRoom.id)
        .where(DealRoomMilestone.id == milestone_id, DealRoom.organization_id == org_id)
    )
    if not ms:
        return None
    if payload.title is not None:
        ms.title = payload.title
    if payload.description is not None:
        ms.description = payload.description
    if payload.due_date is not None:
        ms.due_date = payload.due_date
    if payload.is_completed is not None:
        ms.is_completed = payload.is_completed
        ms.completed_at = now() if payload.is_completed else None

    session.commit()
    session.refresh(ms)
    return ms


def record_buyer_telemetry(session: Session, slug: str, event: TelemetryEvent) -> DealRoomTelemetry | None:
    room = session.scalar(select(DealRoom).where(DealRoom.slug == slug))
    if not room:
        return None
    tel = DealRoomTelemetry(
        deal_room_id=room.id,
        stakeholder_email=event.stakeholder_email,
        event_type=event.event_type,
        dwell_seconds=event.dwell_seconds,
        page_name=event.page_name,
    )
    session.add(tel)
    session.commit()
    session.refresh(tel)
    return tel


def sign_deal_room(session: Session, slug: str, req: SignDealRoomRequest) -> DealRoom | None:
    room = session.scalar(select(DealRoom).where(DealRoom.slug == slug))
    if not room or room.status == "revoked":
        return None
    if getattr(room, "expires_at", None):
        exp = room.expires_at if room.expires_at.tzinfo else room.expires_at.replace(tzinfo=timezone.utc)
        if exp < now():
            return None
    room.e_signature_status = "signed"
    room.signer_name = req.signer_name
    room.signer_email = req.signer_email
    room.signed_at = now()
    room.status = "signed"

    # Mark all e-sign milestones as completed
    for ms in room.milestones:
        if "signature" in ms.title.lower() or "agreement" in ms.title.lower():
            ms.is_completed = True
            ms.completed_at = now()

    session.commit()
    session.refresh(room)
    return room
