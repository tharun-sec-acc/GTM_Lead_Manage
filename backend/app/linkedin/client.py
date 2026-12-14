"""LinkedIn OAuth 2.0 + REST API client.

Covers the self-serve LinkedIn products relevant to this app:

* Sign In with LinkedIn using OpenID Connect (``openid profile email``)
* Share on LinkedIn (``w_member_social`` member posts, ``w_organization_social``
  organization posts when the app has the Marketing Developer Platform product)
* Community Management read scopes (``r_organization_social``, ``rw_organization_admin``)

Messaging: LinkedIn does not offer a general member DM API. 1:1 outreach is
only available to approved Sales Navigator / partner integrations, so this
client deliberately exposes no DM method.
"""

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import OAuthConnection
from app.auth.security import decrypt_token, encrypt_token
from app.config import settings

logger = logging.getLogger(__name__)

LINKEDIN_AUTHORIZE_URL = "https://www.linkedin.com/oauth/v2/authorization"
LINKEDIN_TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
LINKEDIN_API_BASE = "https://api.linkedin.com"
LINKEDIN_USERINFO_URL = f"{LINKEDIN_API_BASE}/v2/userinfo"

DEFAULT_SCOPES = "openid profile email w_member_social"


class LinkedInAPIError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None,
                 service_error_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.service_error_code = service_error_code


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class LinkedInClient:
    """Per-organization LinkedIn client backed by an OAuthConnection."""

    def __init__(self, session: Session, organization_id: str):
        self.session = session
        self.organization_id = organization_id

    # ------------------------------ connection ------------------------------

    def get_connection(self) -> OAuthConnection | None:
        return self.session.scalar(
            select(OAuthConnection).where(
                OAuthConnection.organization_id == self.organization_id,
                OAuthConnection.provider == "linkedin",
                OAuthConnection.status != "disconnected",
            ).order_by(OAuthConnection.created_at.desc())
        )

    def is_connected(self) -> bool:
        conn = self.get_connection()
        return bool(conn and conn.status == "connected")

    # ------------------------------ OAuth tokens ----------------------------

    def get_access_token(self) -> str:
        conn = self.get_connection()
        if not conn:
            raise LinkedInAPIError("LinkedIn is not connected for this organization.", status_code=401)
        expires_at = _ensure_utc(conn.access_token_expires_at)
        if (
            conn.access_token_encrypted
            and expires_at
            and expires_at > datetime.now(timezone.utc) + timedelta(seconds=300)
        ):
            return decrypt_token(conn.access_token_encrypted)
        return self.refresh_access_token()

    def refresh_access_token(self) -> str:
        conn = self.get_connection()
        if not conn or not conn.refresh_token_encrypted:
            raise LinkedInAPIError(
                "LinkedIn session expired and no refresh token is stored. Reconnect LinkedIn.",
                status_code=401,
            )
        try:
            response = httpx.post(
                LINKEDIN_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": decrypt_token(conn.refresh_token_encrypted),
                    "client_id": (settings.linkedin_client_id or "").strip(),
                    "client_secret": (settings.linkedin_client_secret or "").strip(),
                },
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise LinkedInAPIError(f"LinkedIn token refresh failed: {exc}", status_code=502) from exc
        data = self._json_or_raise(response, "LinkedIn token refresh")
        access_token = data.get("access_token")
        if not access_token:
            raise LinkedInAPIError(
                f"LinkedIn token refresh rejected: {data.get('error_description') or data}",
                status_code=response.status_code,
            )
        conn.access_token_encrypted = encrypt_token(str(access_token))
        expires_in = int(data.get("expires_in") or 5184000)
        conn.access_token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        if data.get("refresh_token"):
            conn.refresh_token_encrypted = encrypt_token(str(data["refresh_token"]))
        if data.get("scope"):
            conn.scopes = str(data["scope"]).split()
        conn.status = "connected"
        conn.error_message = None
        conn.updated_at = datetime.now(timezone.utc)
        self.session.flush()
        return str(access_token)

    def exchange_code(self, code: str) -> dict:
        """Exchange an authorization code for tokens (used during OAuth callback)."""
        try:
            response = httpx.post(
                LINKEDIN_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.linkedin_redirect_uri,
                    "client_id": (settings.linkedin_client_id or "").strip(),
                    "client_secret": (settings.linkedin_client_secret or "").strip(),
                },
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise LinkedInAPIError(f"LinkedIn token exchange failed: {exc}", status_code=502) from exc
        return self._json_or_raise(response, "LinkedIn token exchange")

    # ------------------------------ API requests ----------------------------

    def request(self, method: str, path: str, *, json: dict | None = None,
                params: dict | None = None, versioned: bool = True) -> Any:
        if not path.startswith("http"):
            base = f"{LINKEDIN_API_BASE}/rest" if versioned else LINKEDIN_API_BASE
            path = f"{base}/{path.lstrip('/')}"
        attempt = 0
        while attempt < 2:
            attempt += 1
            token = self.get_access_token()
            try:
                response = httpx.request(
                    method,
                    path,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "LinkedIn-Version": "202501",
                        "X-Restli-Protocol-Version": "2.0.0",
                        "Content-Type": "application/json",
                    },
                    json=json,
                    params=params,
                    timeout=30.0,
                )
            except httpx.HTTPError as exc:
                raise LinkedInAPIError(f"LinkedIn request failed: {exc}", status_code=502) from exc
            if response.status_code == 401 and attempt == 1:
                self.refresh_access_token()
                continue
            return self._json_or_raise(response, f"LinkedIn {method} {path}")
        raise LinkedInAPIError("LinkedIn request failed after token refresh.", status_code=401)

    @staticmethod
    def _json_or_raise(response: httpx.Response, context: str) -> Any:
        try:
            data = response.json()
        except ValueError:
            data = {"raw": response.text[:500]}
        if response.status_code >= 400:
            message = data.get("message") or data.get("error_description") or response.text[:300]
            code = data.get("status") or (data.get("serviceErrorCode") if isinstance(data, dict) else None)
            raise LinkedInAPIError(
                f"{context} failed ({response.status_code}): {message}",
                status_code=response.status_code,
                service_error_code=code if isinstance(code, int) else None,
            )
        return data

    # ------------------------------ API surface -----------------------------

    def get_userinfo(self) -> dict:
        """OpenID Connect userinfo: sub, name, email, picture."""
        token = self.get_access_token()
        response = httpx.get(
            LINKEDIN_USERINFO_URL,
            headers={"Authorization": f"Bearer {token}"},
            timeout=20.0,
        )
        return self._json_or_raise(response, "LinkedIn userinfo")

    def create_member_post(self, text: str, *, visibility: str = "PUBLIC") -> dict:
        """Share a post as the connected member (w_member_social)."""
        conn = self.get_connection()
        if not conn:
            raise LinkedInAPIError("LinkedIn is not connected.", status_code=401)
        member_id = (conn.connection_metadata or {}).get("member_id")
        if not member_id:
            raise LinkedInAPIError("LinkedIn member id is missing; reconnect LinkedIn.", status_code=400)
        return self.request("POST", "posts", json={
            "author": f"urn:li:person:{member_id}",
            "commentary": text[:3000],
            "visibility": visibility,
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        })

    def create_organization_post(self, organization_id: str, text: str, *,
                                 visibility: str = "PUBLIC") -> dict:
        """Share a post as a LinkedIn organization page.

        Requires the app to hold ``w_organization_social`` and the member to
        be an admin of the page.
        """
        return self.request("POST", "posts", json={
            "author": f"urn:li:organization:{organization_id}",
            "commentary": text[:3000],
            "visibility": visibility,
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        })

    def list_organization_pages(self) -> list[dict]:
        """List LinkedIn organization pages the connected member administers.

        Requires ``rw_organization_admin`` / ``r_organization_social`` scopes.
        """
        data = self.request(
            "GET",
            "organizationalEntityAcls",
            versioned=False,
            params={
                "q": "roleAssignee",
                "role": "ADMINISTRATOR",
                "state": "APPROVED",
                "projection": "(elements*(roleAssignee~))",
            },
        )
        pages = []
        for element in (data.get("elements") or []):
            assignee = element.get("roleAssignee") or ""
            if "organization" in assignee:
                org_id = assignee.rsplit(":", 1)[-1]
                pages.append({"organization_id": org_id, "author_urn": assignee})
        return pages

    def get_member_profile(self, member_id: str) -> dict:
        """Fetch a member profile via the People lookup (best-effort fields)."""
        return self.request(
            "GET",
            f"people/(memberId:{member_id})",
            params={
                "projection": "(id,firstName,lastName,headline,publicIdentifier)",
            },
        )
