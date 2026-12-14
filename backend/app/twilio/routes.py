"""Twilio OAuth routes — Authorization Code flow for telephony."""

import hashlib
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.config import settings
from app.database import get_db
from app.twilio.client import TwilioAPIError
from app.twilio.service import TwilioService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/twilio", tags=["twilio-oauth"])


def _browser_hash(request: Request) -> str:
    ua = request.headers.get("user-agent", "")
    ip = request.client.host if request.client else ""
    return hashlib.sha256(f"{ua}:{ip}".encode("utf-8")).hexdigest()


def _frontend_url(path: str) -> str:
    base = (settings.app_public_url or "http://localhost:3000").rstrip("/")
    return f"{base}{path}"


@router.get("/oauth/authorize")
def twilio_authorize(
    request: Request,
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    """Start Twilio OAuth (Authorization Code grant) for this organization."""
    service = TwilioService(session, ctx.org_id, ctx.user.id if ctx.user else None)
    try:
        url, _state = service.generate_authorization_url(_browser_hash(request))
        session.commit()
        return {"authorization_url": url}
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.get("/oauth/callback")
def twilio_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    session: Session = Depends(get_db),
):
    if error or not code or not state:
        logger.warning("Twilio OAuth denied/failed: %s %s", error, error_description)
        return RedirectResponse(_frontend_url("/settings/integrations?twilio=error"))
    service = TwilioService(session)
    try:
        service.handle_oauth_callback(code, state)
        session.commit()
        return RedirectResponse(_frontend_url("/settings/integrations?twilio=connected"))
    except Exception as exc:
        session.rollback()
        logger.error("Twilio OAuth callback failed: %s", exc)
        return RedirectResponse(_frontend_url("/settings/integrations?twilio=error"))


@router.get("/connection")
def twilio_connection(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    service = TwilioService(session, ctx.org_id)
    return service.get_connection_status()


@router.post("/verify")
def twilio_verify(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    service = TwilioService(session, ctx.org_id)
    try:
        result = service.verify()
        session.commit()
        return result
    except TwilioAPIError as exc:
        session.rollback()
        raise HTTPException(exc.status_code or 502, str(exc)) from exc


@router.post("/disconnect")
def twilio_disconnect(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    service = TwilioService(session, ctx.org_id)
    service.disconnect()
    session.commit()
    return {"message": "Twilio disconnected."}
