from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.database import get_db
from app.deal_rooms.schemas import (
    DealRoomCreate,
    DealRoomOut,
    MilestoneCreate,
    MilestoneOut,
    MilestoneUpdate,
    SignDealRoomRequest,
    TelemetryEvent,
    TelemetryOut,
)
from app.deal_rooms.service import (
    create_deal_room,
    get_deal_room_by_id,
    get_deal_room_by_slug,
    list_deal_rooms,
    record_buyer_telemetry,
    sign_deal_room,
    update_milestone,
)

router = APIRouter(prefix="/deal-rooms", tags=["deal-rooms"])
public_router = APIRouter(prefix="/public/deal-room", tags=["public-deal-room"])


@router.get("", response_model=list[DealRoomOut])
def get_deal_rooms(
    status: str | None = Query(None),
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Retrieve Digital Sales Rooms and Mutual Action Plans for the tenant."""
    return list_deal_rooms(session=session, org_id=tenant.organization.id, status=status)


@router.post("", response_model=DealRoomOut, status_code=status.HTTP_201_CREATED)
def post_deal_room(
    payload: DealRoomCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Generate an autonomous Digital Sales Room with collaborative Mutual Action Plan."""
    room = create_deal_room(session=session, org_id=tenant.organization.id, payload=payload)
    detail = get_deal_room_by_id(session=session, org_id=tenant.organization.id, room_id=room.id)
    return detail


@router.get("/{room_id}", response_model=DealRoomOut)
def get_room_detail(
    room_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Get full Deal Room details with milestone states and telemetry summary."""
    detail = get_deal_room_by_id(session=session, org_id=tenant.organization.id, room_id=room_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Deal Room not found.")
    return detail


@router.patch("/milestones/{milestone_id}", response_model=MilestoneOut)
def patch_milestone(
    milestone_id: str,
    payload: MilestoneUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Update a Mutual Action Plan milestone (e.g. toggle completion or adjust due date)."""
    ms = update_milestone(
        session=session,
        org_id=tenant.organization.id,
        milestone_id=milestone_id,
        payload=payload,
    )
    if not ms:
        raise HTTPException(status_code=404, detail="Milestone not found.")
    return ms


@router.post("/{room_id}/revoke")
def revoke_deal_room(
    room_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Revokes external buyer access to a Deal Room link immediately."""
    from app.deal_rooms.models import DealRoom

    room = session.scalar(
        select(DealRoom).where(
            DealRoom.id == room_id,
            DealRoom.organization_id == tenant.organization.id,
        )
    )
    if not room:
        raise HTTPException(status_code=404, detail="Deal Room not found.")
    room.status = "revoked"
    session.commit()
    return {"status": "revoked", "room_id": room.id, "slug": room.slug}


# --- Public Endpoints for Buyer Digital Sales Room Portal ---


@public_router.get("/{slug}")
def get_public_room(slug: str, session: Session = Depends(get_db)):
    """Public digital sales room portal view for client stakeholders."""
    room = get_deal_room_by_slug(session=session, slug=slug)
    if not room:
        raise HTTPException(status_code=404, detail="Deal Room not found or expired.")
    return room


@public_router.post("/{slug}/track", status_code=status.HTTP_204_NO_CONTENT)
def post_telemetry(slug: str, event: TelemetryEvent, session: Session = Depends(get_db)):
    """Record buyer engagement telemetry (pricing dwell time, forward, downloads)."""
    record_buyer_telemetry(session=session, slug=slug, event=event)
    return None


@public_router.post("/{slug}/sign")
def sign_room(slug: str, req: SignDealRoomRequest, session: Session = Depends(get_db)):
    """Execute native e-Signature and accept commercial proposal."""
    room = sign_deal_room(session=session, slug=slug, req=req)
    if not room:
        raise HTTPException(status_code=404, detail="Deal Room not found.")
    return {
        "success": True,
        "message": f"Proposal successfully signed by {req.signer_name} ({req.signer_email})",
        "signed_at": room.signed_at,
        "e_signature_status": room.e_signature_status,
    }
