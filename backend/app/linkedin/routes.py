"""LinkedIn OAuth + content API routes.

OAuth flow is organization-bound: the authorize endpoint requires an
authenticated tenant user and stores org/user in the signed state row, so the
unauthenticated callback can safely attach tokens to the right org.
"""

import hashlib
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.config import settings
from app.database import get_db
from app.linkedin.client import LinkedInAPIError
from app.linkedin.schemas import LinkedInOrgPostRequest, LinkedInPostRequest
from app.linkedin.service import LinkedInService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/linkedin", tags=["linkedin"])


def _browser_hash(request: Request) -> str:
    ua = request.headers.get("user-agent", "")
    ip = request.client.host if request.client else ""
    return hashlib.sha256(f"{ua}:{ip}".encode("utf-8")).hexdigest()


def _frontend_url(path: str) -> str:
    base = (settings.app_public_url or "http://localhost:3000").rstrip("/")
    return f"{base}{path}"


@router.get("/oauth/authorize")
def linkedin_authorize(
    request: Request,
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    """Start LinkedIn OAuth 2.0 for the current organization."""
    service = LinkedInService(session, ctx.org_id, ctx.user.id if ctx.user else None)
    try:
        url, _state = service.generate_authorization_url(_browser_hash(request))
        session.commit()
        return {"authorization_url": url}
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.get("/oauth/callback")
def linkedin_callback(
    code: str = Query(...),
    state: str = Query(...),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    session: Session = Depends(get_db),
):
    """LinkedIn redirects here after consent; exchanges code for tokens."""
    if error:
        logger.warning("LinkedIn OAuth denied: %s %s", error, error_description)
        return RedirectResponse(_frontend_url("/settings/integrations?linkedin=error"))
    service = LinkedInService(session)
    try:
        service.handle_oauth_callback(code, state)
        session.commit()
        return RedirectResponse(_frontend_url("/settings/integrations?linkedin=connected"))
    except Exception as exc:
        session.rollback()
        logger.error("LinkedIn OAuth callback failed: %s", exc)
        return RedirectResponse(_frontend_url("/settings/integrations?linkedin=error"))


@router.get("/connection")
def linkedin_connection(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    service = LinkedInService(session, ctx.org_id)
    return service.get_connection_status()


@router.post("/verify")
def linkedin_verify(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    service = LinkedInService(session, ctx.org_id)
    try:
        result = service.verify()
        session.commit()
        return result
    except LinkedInAPIError as exc:
        session.rollback()
        raise HTTPException(exc.status_code or 502, str(exc)) from exc


@router.post("/disconnect")
def linkedin_disconnect(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    service = LinkedInService(session, ctx.org_id)
    service.disconnect()
    session.commit()
    return {"message": "LinkedIn disconnected."}


@router.post("/posts")
def linkedin_create_post(
    data: LinkedInPostRequest,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Publish a post as the connected LinkedIn member (w_member_social)."""
    service = LinkedInService(session, ctx.org_id)
    try:
        return service.create_member_post(data.text, visibility=data.visibility)
    except LinkedInAPIError as exc:
        raise HTTPException(exc.status_code or 502, str(exc)) from exc


@router.post("/posts/organization")
def linkedin_create_org_post(
    data: LinkedInOrgPostRequest,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Publish a post as a LinkedIn organization page (w_organization_social)."""
    service = LinkedInService(session, ctx.org_id)
    try:
        return service.create_organization_post(data.organization_id, data.text,
                                                visibility=data.visibility)
    except LinkedInAPIError as exc:
        raise HTTPException(exc.status_code or 502, str(exc)) from exc


@router.get("/organization-pages")
def linkedin_org_pages(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """List LinkedIn organization pages the member administers."""
    service = LinkedInService(session, ctx.org_id)
    try:
        return {"pages": service.list_organization_pages()}
    except LinkedInAPIError as exc:
        raise HTTPException(exc.status_code or 502, str(exc)) from exc
