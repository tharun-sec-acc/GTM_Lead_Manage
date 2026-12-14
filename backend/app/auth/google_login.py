"""Google Sign-In for the application login page.

Authorization-code flow against Google's OIDC endpoints, reusing the
existing ``google_client_id`` / ``google_client_secret`` settings. The
Google identity is mapped onto the platform's own User/Organization model
and the normal session cookies + JWT are issued — downstream auth is
identical to password login.

Flow:
    GET /auth/google/start     → 302 to Google consent (state in HttpOnly cookie)
    GET /auth/google/callback  → verify id_token → find-or-create user+org
                               → set auth cookies → 303 to frontend
                                  /auth/callback#access_token=…&refresh_token=…
    GET /auth/google/status    → whether sign-in is configured

Security notes:
- state is a random nonce echoed in an HttpOnly SameSite=Lax cookie and
  compared constant-time; it also carries the post-login redirect path
  (validated to a local path only).
- id_token is verified against Google's certs (aud, iss, exp, email_verified).
- New Google users are created verified (Google attests the address) with an
  unusable random password hash; they cannot log in via password until they
  set one.
"""
from __future__ import annotations

import base64
import hmac
import json
import logging
import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import (
    AuditLog,
    Organization,
    OrganizationMember,
    User,
)
from app.auth.routes import (
    clear_auth_cookies,
    set_auth_cookies,
    slugify,
)
from app.auth.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
)
from app.config import settings
from app.database import get_db
from app.observability.spans import business_span

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/google", tags=["Authentication"])

_STATE_COOKIE = "google_login_state"
_STATE_TTL_SECONDS = 600
_SCOPES = "openid email profile"
_TOKEN_URI = "https://oauth2.googleapis.com/token"
_AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"
_CERTS_URI = "https://www.googleapis.com/oauth2/v3/certs"


def _configured() -> bool:
    return bool(settings.google_client_id and settings.google_client_secret)


def _redirect_uri(request: Request) -> str:
    if settings.google_login_redirect_uri:
        return settings.google_login_redirect_uri
    return str(request.base_url).rstrip("/") + "/auth/google/callback"


def _frontend_url() -> str:
    return (settings.frontend_base_url or "http://localhost:3000").rstrip("/")


def _safe_redirect(path: str | None) -> str:
    """Only local absolute paths are honored — never external URLs."""
    if path and path.startswith("/") and not path.startswith("//"):
        return path
    return "/overview"


def _encode_state(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_state(raw: str) -> dict | None:
    try:
        pad = "=" * (-len(raw) % 4)
        return json.loads(base64.urlsafe_b64decode(raw + pad))
    except Exception:
        return None


def _exchange_code(code: str, redirect_uri: str) -> dict:
    """Swap the authorization code for tokens. Isolated for testability."""
    resp = httpx.post(_TOKEN_URI, data={
        "code": code,
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }, timeout=15)
    if resp.status_code != 200:
        raise RuntimeError(f"Google token exchange failed: HTTP {resp.status_code}")
    return resp.json()


def _verify_id_token(token: str) -> dict:
    """Verify signature, audience, issuer and expiry via google-auth."""
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2 import id_token as google_id_token
    return google_id_token.verify_oauth2_token(
        token, GoogleRequest(), settings.google_client_id)


@router.get("/status")
def google_login_status():
    return {"enabled": _configured(),
            "provider": "google",
            "scopes": _SCOPES.split()}


@router.get("/start")
def google_login_start(request: Request, redirect: str = "/overview"):
    if not _configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is not configured on this deployment.")
    state = secrets.token_urlsafe(32)
    payload = _encode_state({
        "state": state,
        "redirect": _safe_redirect(redirect),
        "nonce": secrets.token_urlsafe(16),
    })
    params = urlencode({
        "client_id": settings.google_client_id,
        "redirect_uri": _redirect_uri(request),
        "response_type": "code",
        "scope": _SCOPES,
        "state": payload,
        "access_type": "online",
        "prompt": "select_account",
        "nonce": json.loads(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )["nonce"],
    })
    resp = RedirectResponse(f"{_AUTH_URI}?{params}", status_code=302,
                            headers={"Cache-Control": "no-store"})
    # The cookie binds the OAuth state to this browser (login-CSRF defense).
    resp.set_cookie(_STATE_COOKIE, payload, max_age=_STATE_TTL_SECONDS,
                    httponly=True, samesite="lax", secure=settings.cookie_secure,
                    path="/auth/google")
    return resp


@router.get("/callback")
def google_login_callback(request: Request,
                          session: Session = Depends(get_db)):
    cookie_raw = request.cookies.get(_STATE_COOKIE, "")
    state_raw = request.query_params.get("state", "")

    error = request.query_params.get("error")
    if error:
        logger.info("Google sign-in aborted by user: %s", error)
        return _redirect_error("access_denied" if error == "access_denied"
                               else "google_error")

    state = _decode_state(state_raw)
    cookie = _decode_state(cookie_raw)
    if (not state or not cookie
            or not hmac.compare_digest(state.get("state", ""),
                                       cookie.get("state", ""))
            or state.get("state") != cookie.get("state")):
        raise HTTPException(status_code=400,
                            detail="OAuth state is invalid or expired.")

    code = request.query_params.get("code")
    if not code:
        raise HTTPException(status_code=400,
                            detail="Google authorization code is missing.")

    with business_span("auth.google_login", module="auth",
                       operation="oauth_callback",
                       attributes={"provider": "google"}) as span:
        try:
            tokens = _exchange_code(code, _redirect_uri(request))
            id_token = tokens.get("id_token")
            if not id_token:
                raise RuntimeError("Google did not return an identity token.")
            identity = _verify_id_token(id_token)
        except Exception as exc:
            logger.warning("Google sign-in token verification failed: %s", exc)
            span.set_attribute("error_category", "provider_error")
            return _redirect_error("token_exchange")

        email = str(identity.get("email", "")).lower().strip()
        if identity.get("email_verified") is not True or not email:
            logger.warning("Google sign-in rejected unverified email")
            return _redirect_error("email_unverified")

        span.set_attribute("user.email_domain",
                           email.split("@")[-1] if "@" in email else "unknown")

        user = session.scalar(select(User).where(User.email == email))
        created = False
        if user is None:
            name = str(identity.get("name") or email.split("@")[0])
            user = User(
                email=email,
                # Google users have no password; random hash keeps the
                # column non-null and is never a valid credential.
                hashed_password=hash_password(secrets.token_urlsafe(32)),
                full_name=name[:200],
                is_active=True,
                is_verified=True,
            )
            session.add(user)
            session.flush()
            created = True
        if not user.is_active:
            return _redirect_error("account_disabled")
        if not user.is_verified:
            user.is_verified = True  # Google attests the address.

        # Resolve organization: first active membership, else personal org.
        member = session.scalar(
            select(OrganizationMember)
            .where(OrganizationMember.user_id == user.id,
                   OrganizationMember.status == "active")
            .order_by(OrganizationMember.joined_at.asc()))
        if member:
            org = session.get(Organization, member.organization_id)
            role = "super_admin" if user.is_superadmin else member.role
        else:
            base_slug = slugify(f"{user.full_name or email}'s Workspace")
            slug, counter = base_slug, 1
            while session.scalar(select(Organization).where(
                    Organization.slug == slug)):
                slug = f"{base_slug}-{counter}"
                counter += 1
            org = Organization(name=f"{user.full_name or email}'s Workspace",
                               slug=slug, plan="pro", status="active",
                               settings={"tier": "pro"})
            session.add(org)
            session.flush()
            member = OrganizationMember(organization_id=org.id,
                                        user_id=user.id, role="owner",
                                        status="active")
            session.add(member)
            role = "owner"

        session.add(AuditLog(
            organization_id=org.id, user_id=user.id,
            action="user_google_login" if not created else "user_google_signup",
            resource_type="session"))
        session.commit()

        role = "super_admin" if user.is_superadmin else role
        access_token, _, _ = create_access_token(
            user.id, org.id, role, user.is_superadmin,
            session_epoch=user.session_epoch)
        refresh_token, _, _ = create_refresh_token(
            user.id, org.id, session_epoch=user.session_epoch)

    target = _frontend_url() + "/auth/callback#" + urlencode({
        "access_token": access_token,
        "refresh_token": refresh_token,
        "redirect": state.get("redirect", "/overview"),
    })
    resp = RedirectResponse(target, status_code=303,
                            headers={"Cache-Control": "no-store",
                                     "Referrer-Policy": "no-referrer"})
    set_auth_cookies(resp, access_token, refresh_token)
    resp.delete_cookie(_STATE_COOKIE, path="/auth/google")
    logger.info("Google sign-in %s for user %s", "signup" if created else "login", user.id)
    return resp


def _redirect_error(reason: str) -> RedirectResponse:
    target = (_frontend_url() + "/login?google_error=" + reason)
    resp = RedirectResponse(target, status_code=303,
                            headers={"Cache-Control": "no-store"})
    resp.delete_cookie(_STATE_COOKIE, path="/auth/google")
    return resp
