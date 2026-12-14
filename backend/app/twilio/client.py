"""Twilio OAuth 2.0 client.

Implements the Authorization Code grant documented at
twilio.com/docs/iam/oauth-apps:

* authorize: https://oauth.twilio.com/v2/authorize
* token:     POST https://oauth.twilio.com/v2/token
* refresh:   grant_type=refresh_token (requires ``offline_access`` scope)
* API calls: Bearer token against https://api.twilio.com
"""

import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import OAuthConnection
from app.auth.security import decrypt_token, encrypt_token
from app.config import settings

logger = logging.getLogger(__name__)

TWILIO_AUTHORIZE_URL = "https://oauth.twilio.com/v2/authorize"
TWILIO_TOKEN_URL = "https://oauth.twilio.com/v2/token"
TWILIO_API_BASE = "https://api.twilio.com/2010-04-01"


class TwilioAPIError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class TwilioOAuthClient:
    def __init__(self, session: Session, organization_id: str):
        self.session = session
        self.organization_id = organization_id

    # ------------------------------ connection ------------------------------

    def get_connection(self) -> OAuthConnection | None:
        return self.session.scalar(
            select(OAuthConnection).where(
                OAuthConnection.organization_id == self.organization_id,
                OAuthConnection.provider == "twilio",
                OAuthConnection.status != "disconnected",
            ).order_by(OAuthConnection.created_at.desc())
        )

    def is_connected(self) -> bool:
        conn = self.get_connection()
        return bool(conn and conn.status == "connected")

    # ------------------------------ OAuth tokens ----------------------------

    def authorization_url(self, state: str) -> str:
        client_id = (settings.twilio_oauth_client_id or "").strip()
        if not client_id:
            raise ValueError("TWILIO_OAUTH_CLIENT_ID is not configured.")
        params = {
            "client_id": client_id,
            "response_type": "code",
            "scope": settings.twilio_oauth_scopes or "offline_access",
            "redirect_uri": settings.twilio_oauth_redirect_uri,
            "state": state,
        }
        return f"{TWILIO_AUTHORIZE_URL}?{urlencode(params)}"

    def exchange_code(self, code: str) -> dict:
        return self._token_request({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.twilio_oauth_redirect_uri,
        })

    def get_access_token(self) -> str:
        conn = self.get_connection()
        if not conn:
            raise TwilioAPIError("Twilio is not connected for this organization.", status_code=401)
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
            raise TwilioAPIError(
                "Twilio session expired and no refresh token is stored. Reconnect Twilio.",
                status_code=401,
            )
        data = self._token_request({
            "grant_type": "refresh_token",
            "refresh_token": decrypt_token(conn.refresh_token_encrypted),
        })
        self._store_tokens(conn, data)
        return str(data["access_token"])

    def _token_request(self, extra: dict) -> dict:
        payload = {
            "client_id": (settings.twilio_oauth_client_id or "").strip(),
            "client_secret": (settings.twilio_oauth_client_secret or "").strip(),
            **extra,
        }
        try:
            response = httpx.post(
                TWILIO_TOKEN_URL,
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise TwilioAPIError(f"Twilio token request failed: {exc}", status_code=502) from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400 or not data.get("access_token"):
            raise TwilioAPIError(
                f"Twilio token request rejected ({response.status_code}): "
                f"{data.get('error_description') or data.get('error') or response.text[:300]}",
                status_code=response.status_code,
            )
        return data

    def _store_tokens(self, conn: OAuthConnection, data: dict) -> None:
        conn.access_token_encrypted = encrypt_token(str(data["access_token"]))
        expires_in = int(data.get("expires_in") or 3600)
        conn.access_token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        if data.get("refresh_token"):
            conn.refresh_token_encrypted = encrypt_token(str(data["refresh_token"]))
        conn.status = "connected"
        conn.error_message = None
        conn.updated_at = datetime.now(timezone.utc)
        self.session.flush()

    # ------------------------------- Twilio API ------------------------------

    def api_request(self, method: str, path: str, **kwargs) -> dict:
        """Authenticated call to api.twilio.com with the OAuth Bearer token."""
        token = self.get_access_token()
        url = f"{TWILIO_API_BASE}/{path.lstrip('/')}"
        try:
            response = httpx.request(
                method,
                url,
                headers={"Authorization": f"Bearer {token}"},
                timeout=20.0,
                **kwargs,
            )
        except httpx.HTTPError as exc:
            raise TwilioAPIError(f"Twilio API request failed: {exc}", status_code=502) from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400:
            message = data.get("message") or response.text[:300]
            raise TwilioAPIError(
                f"Twilio API error {response.status_code}: {message}",
                status_code=response.status_code,
            )
        return data

    def list_accounts(self) -> dict:
        """Accounts visible to this OAuth grant — used for verify + discovery."""
        return self.api_request("GET", "Accounts.json")
