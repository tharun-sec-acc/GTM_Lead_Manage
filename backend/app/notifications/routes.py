"""Notification center API.

Aggregates "needs attention" items across domain modules into a single
per-user feed with per-category read cursors.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
from app.database import get_db
from app.notifications import service
from app.notifications.schemas import (
    MarkReadRequest,
    MarkReadResponse,
    NotificationListResponse,
    NotificationSummaryResponse,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/summary", response_model=NotificationSummaryResponse)
def notification_summary(
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Unread counts per category — polled by the topbar bell."""
    data = service.get_summary(
        session, tenant.org_id, tenant.user.id if tenant.user else None
    )
    return NotificationSummaryResponse(**data)


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    category: str | None = Query(None),
    unread_only: bool = Query(False),
    limit: int = Query(30, ge=1, le=100),
    before: datetime | None = Query(None),
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Unified feed of items needing attention, newest first."""
    data = service.list_notifications(
        session,
        tenant.org_id,
        tenant.user.id if tenant.user else None,
        category=category,
        unread_only=unread_only,
        limit=limit,
        before=before,
    )
    return NotificationListResponse(**data)


@router.post("/read", response_model=MarkReadResponse)
def mark_notifications_read(
    data: MarkReadRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Advance read cursors for the given categories (or all)."""
    result = service.mark_read(
        session,
        tenant.org_id,
        tenant.user.id if tenant.user else None,
        categories=data.categories,
        upto=data.upto,
    )
    return MarkReadResponse(**result)
