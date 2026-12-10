"""Landing pages: tenant CRUD plus public render/track/submit endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
from app.database import get_db
from app.landing import service
from app.landing.models import LandingPage
from app.landing.schemas import (
    LandingPageCreate,
    LandingPageEventIn,
    LandingPageOut,
    LandingPagePublicOut,
    LandingPageUpdate,
    LandingSubmission,
)

router = APIRouter(prefix="/landing-pages", tags=["landing-pages"])
public_router = APIRouter(prefix="/public/landing", tags=["public-landing"])


def _out(page: LandingPage) -> LandingPageOut:
    return LandingPageOut.model_validate(page)


# ------------------------------ authenticated ------------------------------


@router.get("", response_model=list[LandingPageOut])
def list_landing_pages(
    status_filter: str | None = Query(default=None, alias="status"),
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return [_out(p) for p in service.list_pages(session, tenant.org_id, status_filter)]


@router.post("", response_model=LandingPageOut, status_code=status.HTTP_201_CREATED)
def create_landing_page(
    payload: LandingPageCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    try:
        return _out(service.create_page(session, tenant.org_id, payload))
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


@router.get("/{page_id}", response_model=LandingPageOut)
def get_landing_page(
    page_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    page = service.get_page(session, tenant.org_id, page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Landing page not found.")
    return _out(page)


@router.patch("/{page_id}", response_model=LandingPageOut)
def update_landing_page(
    page_id: str,
    payload: LandingPageUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    try:
        page = service.update_page(session, tenant.org_id, page_id, payload)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Landing page not found.")
    return _out(page)


@router.delete("/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_landing_page(
    page_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    if not service.delete_page(session, tenant.org_id, page_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Landing page not found.")


@router.post("/{page_id}/publish", response_model=LandingPageOut)
def publish_landing_page(
    page_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    page = service.set_status(session, tenant.org_id, page_id, "published")
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Landing page not found.")
    return _out(page)


@router.post("/{page_id}/unpublish", response_model=LandingPageOut)
def unpublish_landing_page(
    page_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    page = service.set_status(session, tenant.org_id, page_id, "draft")
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Landing page not found.")
    return _out(page)


@router.post("/{page_id}/duplicate", response_model=LandingPageOut, status_code=status.HTTP_201_CREATED)
def duplicate_landing_page(
    page_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    page = service.duplicate_page(session, tenant.org_id, page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Landing page not found.")
    return _out(page)


@router.get("/{page_id}/stats")
def landing_page_stats(
    page_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    stats = service.page_stats(session, tenant.org_id, page_id)
    if stats is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Landing page not found.")
    return stats


# --------------------------------- public ----------------------------------


def _published(session: Session, slug: str):
    found = service.get_public_page(session, slug)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Page not found.")
    return found


@public_router.get("/{slug}", response_model=LandingPagePublicOut)
def get_public_landing_page(slug: str, session: Session = Depends(get_db)):
    page, _org, form = _published(session, slug)
    return LandingPagePublicOut(**service.public_payload(page, form))


@public_router.post("/{slug}/events", status_code=status.HTTP_201_CREATED)
def track_landing_event(
    slug: str,
    data: LandingPageEventIn,
    session: Session = Depends(get_db),
):
    page, _org, _form = _published(session, slug)
    service.record_event(
        session,
        page,
        data.event_type,
        label=data.label,
        utm=data.utm.model_dump(exclude_none=True),
        referrer=data.referrer,
    )
    return {"status": "recorded"}


@public_router.post("/{slug}/submit", status_code=status.HTTP_201_CREATED)
def submit_landing_page_form(
    slug: str,
    data: LandingSubmission,
    session: Session = Depends(get_db),
):
    page, org, form = _published(session, slug)
    return service.submit_landing_form(session, page, org, form, data)
