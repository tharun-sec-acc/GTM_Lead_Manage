"""Meta (Facebook Login) OAuth routes — one flow for WhatsApp, Messenger, Instagram."""

import hashlib
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.config import settings
from app.database import get_db
from app.meta.client import MetaAPIError
from app.meta.schemas import MetaEmbeddedSignupRequest, MetaWhatsappAssetRequest
from app.meta.service import MetaService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/meta", tags=["meta-oauth"])


def _browser_hash(request: Request) -> str:
    ua = request.headers.get("user-agent", "")
    ip = request.client.host if request.client else ""
    return hashlib.sha256(f"{ua}:{ip}".encode("utf-8")).hexdigest()


def _frontend_url(path: str) -> str:
    base = (settings.app_public_url or "http://localhost:3000").rstrip("/")
    return f"{base}{path}"


@router.get("/oauth/authorize")
def meta_authorize(
    request: Request,
    config_id: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    """Start Facebook Login for Business OAuth for the current organization."""
    service = MetaService(session, ctx.org_id, ctx.user.id if ctx.user else None)
    try:
        url, _state = service.generate_authorization_url(
            _browser_hash(request), config_id=config_id
        )
        session.commit()
        return {"authorization_url": url}
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.get("/oauth/callback")
def meta_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    session: Session = Depends(get_db),
):
    """Facebook redirects here after consent; exchanges code and provisions assets."""
    if error or not code or not state:
        logger.warning("Meta OAuth denied/failed: %s %s", error, error_description)
        return RedirectResponse(_frontend_url("/settings/integrations?meta=error"))
    service = MetaService(session)
    try:
        service.handle_oauth_callback(code, state)
        session.commit()
        return RedirectResponse(_frontend_url("/settings/integrations?meta=connected"))
    except Exception as exc:
        session.rollback()
        logger.error("Meta OAuth callback failed: %s", exc)
        return RedirectResponse(_frontend_url("/settings/integrations?meta=error"))


@router.get("/connection")
def meta_connection(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    service = MetaService(session, ctx.org_id)
    return service.get_connection_status()


@router.post("/disconnect")
def meta_disconnect(
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    service = MetaService(session, ctx.org_id)
    service.disconnect()
    session.commit()
    return {"message": "Meta integrations disconnected."}


@router.get("/embedded-signup/config")
def meta_embedded_signup_config(
    ctx: TenantContext = Depends(get_tenant_context),
):
    """Authenticated (non-secret) configuration for the browser Embedded Signup SDK."""
    if ctx.user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required.")
    app_id = (settings.meta_app_id or "").strip()
    config_id = (settings.meta_oauth_config_id or "").strip()
    return {
        "configured": bool(app_id),
        "app_id": app_id or None,
        "config_id": config_id or None,
        "sdk_version": settings.meta_graph_version or "v21.0",
    }


@router.post("/embedded-signup")
def meta_embedded_signup(
    data: MetaEmbeddedSignupRequest,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Finish Meta JavaScript SDK Embedded Signup and register WhatsApp asset(s).

    Organization binding comes from the authenticated tenant context. The code
    is exchanged server-side; the app secret never reaches the browser.
    """
    service = MetaService(session, ctx.org_id, ctx.user.id if ctx.user else None)
    try:
        result = service.complete_embedded_signup(
            data.code,
            waba_id=data.waba_id,
            phone_number_id=data.phone_number_id,
            display_name=data.display_name,
        )
        session.commit()
        return result
    except MetaAPIError as exc:
        session.rollback()
        code = exc.status_code if exc.status_code and 400 <= exc.status_code < 600 else 502
        raise HTTPException(code, str(exc)) from exc
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive
        session.rollback()
        logger.error("Meta Embedded Signup failed: %s", exc)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Meta Embedded Signup failed.") from exc


@router.post("/assets/whatsapp")
def meta_register_whatsapp(
    data: MetaWhatsappAssetRequest,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Register a WhatsApp phone_number_id discovered via Embedded Signup or
    the Meta Business Manager. The sender is validated against Graph before
    the conversation account is provisioned."""
    service = MetaService(session, ctx.org_id)
    try:
        account = service.register_whatsapp_asset(
            data.phone_number_id, waba_id=data.waba_id, display_name=data.display_name
        )
        session.commit()
        return {
            "status": "connected",
            "account_id": account.id,
            "sender_id": account.sender_id,
            "display_name": account.display_name,
        }
    except MetaAPIError as exc:
        session.rollback()
        raise HTTPException(exc.status_code or 502, str(exc)) from exc
