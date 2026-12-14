"""LinkedIn integration orchestration: OAuth flow, connection lifecycle, posting."""

import hashlib
import logging
import secrets
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import OAuthConnection, now
from app.auth.security import encrypt_token
from app.config import settings
from app.linkedin.client import (
    DEFAULT_SCOPES,
    LINKEDIN_AUTHORIZE_URL,
    LINKEDIN_TOKEN_URL,
    LinkedInAPIError,
    LinkedInClient,
)
from app.linkedin.models import LinkedInOAuthState, now as state_now

logger = logging.getLogger(__name__)

STATE_TTL_MINUTES = 15


class LinkedInService:
    def __init__(self, session: Session, organization_id: str | None = None, user_id: str | None = None):
        self.session = session
        self.organization_id = organization_id
        self.user_id = user_id

    # ------------------------------------------------------------------ OAuth

    def generate_authorization_url(self, browser_hash: str) -> tuple[str, str]:
        client_id = (settings.linkedin_client_id or "").strip()
        if not client_id:
            raise ValueError("LINKEDIN_CLIENT_ID is not configured.")

        raw_state = f"li_state_{secrets.token_urlsafe(24)}"
        state_hash = hashlib.sha256(raw_state.encode("utf-8")).hexdigest()
        self.session.add(LinkedInOAuthState(
            state_hash=state_hash,
            browser_hash=browser_hash,
            organization_id=self.organization_id,
            user_id=self.user_id,
            expires_at=state_now() + timedelta(minutes=STATE_TTL_MINUTES),
        ))
        self.session.flush()

        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": settings.linkedin_redirect_uri,
            "state": raw_state,
            "scope": settings.linkedin_scopes or DEFAULT_SCOPES,
        }
        return f"{LINKEDIN_AUTHORIZE_URL}?{urlencode(params)}", raw_state

    def handle_oauth_callback(self, code: str, state: str) -> OAuthConnection:
        state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
        state_rec = self.session.get(LinkedInOAuthState, state_hash)
        if not state_rec:
            raise ValueError("Invalid or unrecognized LinkedIn OAuth state.")
        if state_rec.consumed_at:
            raise ValueError("LinkedIn OAuth state has already been consumed.")
        exp = state_rec.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=state_now().tzinfo)
        if exp < state_now():
            raise ValueError("LinkedIn OAuth state expired. Please retry.")
        state_rec.consumed_at = state_now()

        org_id = state_rec.organization_id
        user_id = state_rec.user_id
        if not org_id:
            raise ValueError("LinkedIn OAuth state is not bound to an organization.")

        client = LinkedInClient(self.session, org_id)
        token_data = client.exchange_code(code)
        access_token = token_data.get("access_token")
        refresh_token = token_data.get("refresh_token")
        expires_in = int(token_data.get("expires_in") or 5184000)
        scopes = str(token_data.get("scope") or settings.linkedin_scopes or DEFAULT_SCOPES).split()

        if not access_token:
            raise LinkedInAPIError("LinkedIn did not return an access token.", status_code=400)

        # Resolve the member identity via OIDC userinfo.
        profile: dict[str, Any] = {}
        try:
            # Temporary client bound to org; token isn't stored yet so fetch
            # userinfo with the fresh access token directly.
            response = httpx.get(
                "https://api.linkedin.com/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=20.0,
            )
            profile = response.json() if response.status_code < 400 else {}
        except Exception as exc:
            logger.warning("LinkedIn userinfo lookup failed during connect: %s", exc)

        member_id = str(profile.get("sub") or "")
        name = " ".join(p for p in [profile.get("given_name"), profile.get("family_name")] if p).strip()
        email = profile.get("email") or ""
        account_label = email or name or member_id or "linkedin-member"

        conn = self.session.scalar(
            select(OAuthConnection).where(
                OAuthConnection.organization_id == org_id,
                OAuthConnection.provider == "linkedin",
                OAuthConnection.account_email == account_label,
            )
        )
        if conn is None:
            conn = OAuthConnection(
                organization_id=org_id,
                user_id=user_id,
                provider="linkedin",
                account_email=account_label,
            )
            self.session.add(conn)

        conn.user_id = user_id or conn.user_id
        conn.account_id = member_id or conn.account_id
        conn.access_token_encrypted = encrypt_token(str(access_token))
        conn.access_token_expires_at = state_now() + timedelta(seconds=expires_in)
        if refresh_token:
            conn.refresh_token_encrypted = encrypt_token(str(refresh_token))
        conn.scopes = scopes
        conn.status = "connected"
        conn.error_message = None
        conn.updated_at = now()
        conn.connection_metadata = {
            **(conn.connection_metadata or {}),
            "member_id": member_id,
            "name": name,
            "email": email,
            "profile_picture": profile.get("picture"),
        }
        self.session.flush()
        return conn

    # ------------------------------------------------------------- lifecycle

    def get_connection_status(self) -> dict:
        client = LinkedInClient(self.session, self.organization_id or "")
        conn = client.get_connection()
        if not conn:
            return {"connected": False, "status": "not_connected", "scopes": []}
        metadata = conn.connection_metadata or {}
        return {
            "connected": conn.status == "connected",
            "status": conn.status,
            "member_id": metadata.get("member_id"),
            "name": metadata.get("name"),
            "email": metadata.get("email"),
            "account_email": conn.account_email,
            "scopes": conn.scopes or [],
            "expires_at": conn.access_token_expires_at.isoformat() if conn.access_token_expires_at else None,
            "error_message": conn.error_message,
        }

    def disconnect(self) -> None:
        client = LinkedInClient(self.session, self.organization_id or "")
        conn = client.get_connection()
        if conn:
            conn.status = "disconnected"
            conn.error_message = "Disconnected by user."
            conn.updated_at = now()
            self.session.flush()

    def verify(self) -> dict:
        """Live-check the connection by calling LinkedIn userinfo."""
        client = LinkedInClient(self.session, self.organization_id or "")
        profile = client.get_userinfo()
        conn = client.get_connection()
        if conn:
            metadata = dict(conn.connection_metadata or {})
            metadata.update({
                "member_id": profile.get("sub") or metadata.get("member_id"),
                "name": " ".join(p for p in [profile.get("given_name"), profile.get("family_name")] if p).strip() or metadata.get("name"),
                "email": profile.get("email") or metadata.get("email"),
                "profile_picture": profile.get("picture") or metadata.get("profile_picture"),
            })
            conn.connection_metadata = metadata
            conn.updated_at = now()
            self.session.flush()
        return {"verified": True, "profile": profile}

    # ---------------------------------------------------------------- posting

    def create_member_post(self, text: str, *, visibility: str = "PUBLIC") -> dict:
        client = LinkedInClient(self.session, self.organization_id or "")
        if not client.is_connected():
            raise LinkedInAPIError("LinkedIn is not connected for this organization.", status_code=401)
        return client.create_member_post(text, visibility=visibility)

    def create_organization_post(self, organization_urn_id: str, text: str,
                                 *, visibility: str = "PUBLIC") -> dict:
        client = LinkedInClient(self.session, self.organization_id or "")
        if not client.is_connected():
            raise LinkedInAPIError("LinkedIn is not connected for this organization.", status_code=401)
        return client.create_organization_post(organization_urn_id, text, visibility=visibility)

    def list_organization_pages(self) -> list[dict]:
        client = LinkedInClient(self.session, self.organization_id or "")
        if not client.is_connected():
            raise LinkedInAPIError("LinkedIn is not connected for this organization.", status_code=401)
        return client.list_organization_pages()
