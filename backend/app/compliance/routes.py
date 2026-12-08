from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
from app.compliance.models import CommunicationPreference, DsarRequest
from app.compliance.schemas import (
    CommunicationPreferenceResponse,
    CommunicationPreferenceUpdate,
    DsarActionRequest,
    DsarResponse,
)
from app.compliance.service import (
    get_or_create_preference,
    process_dsar_deletion,
    process_dsar_export,
    update_preference_by_token,
)
from app.database import get_db

router = APIRouter(prefix="/compliance", tags=["Compliance & Privacy"])
privacy_router = APIRouter(prefix="/privacy", tags=["Public Privacy Center"])


@router.post("/dsar/export", response_model=DsarResponse, status_code=status.HTTP_201_CREATED)
def export_subject_data(
    payload: DsarActionRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Process a GDPR/CCPA Article 15 Data Subject Access Request (Data Export)."""
    dsar = process_dsar_export(db, ctx.org_id, payload.subject_email, payload.reason)
    db.commit()
    return dsar


@router.post("/dsar/delete", response_model=DsarResponse, status_code=status.HTTP_201_CREATED)
def delete_subject_data(
    payload: DsarActionRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Process a GDPR Article 17 Right to be Forgotten (Data Erasure)."""
    dsar = process_dsar_deletion(db, ctx.org_id, payload.subject_email, payload.reason)
    db.commit()
    return dsar


@router.get("/dsar/requests", response_model=list[DsarResponse])
def list_dsar_requests(
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """List historical audit trail of data subject access requests."""
    return list(
        db.scalars(
            select(DsarRequest)
            .where(DsarRequest.organization_id == ctx.org_id)
            .order_by(DsarRequest.created_at.desc())
            .limit(100)
        ).all()
    )


# Public Preference Center Routes
@privacy_router.get("/preferences/{token}", response_model=CommunicationPreferenceResponse)
def get_preferences(
    token: str,
    db: Session = Depends(get_db),
):
    """Retrieve subscriber communication preferences using a secure unsubscribe/preference token."""
    pref = db.scalar(select(CommunicationPreference).where(CommunicationPreference.token == token))
    if not pref:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preference token not found.")
    return pref


@privacy_router.post("/preferences/{token}", response_model=CommunicationPreferenceResponse)
def update_preferences(
    token: str,
    payload: CommunicationPreferenceUpdate,
    db: Session = Depends(get_db),
):
    """Update subscriber communication preferences or unsubscribe."""
    try:
        updated = update_preference_by_token(db, token, payload)
        db.commit()
        return updated
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
