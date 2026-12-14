"""Twilio OAuth orchestration: Authorization Code flow + connection lifecycle."""

import hashlib
import logging
import secrets

import httpx
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import OAuthConnection, now
from app.auth.security import encrypt_token
from app.config import settings
from app.twilio.client import TwilioAPIError, TwilioOAuthClient
from app.twilio.models import TwilioOAuthState, now as state_now

logger = logging.getLogger(__name__)

STATE_TTL_MINUTES = 15


class TwilioService:
    def __init__(self, session: Session, organization_id: str | None = None,
                 user_id: str | None = None):
        self.session = session
        self.organization_id = organization_id
        self.user_id = user_id

    def generate_authorization_url(self, browser_hash: str) -> tuple[str, str]:
        client = TwilioOAuthClient(self.session, self.organization_id or "")
        raw_state = f"twilio_state_{secrets.token_urlsafe(24)}"
        state_hash = hashlib.sha256(raw_state.encode("utf-8")).hexdigest()
        self.session.add(TwilioOAuthState(
            state_hash=state_hash,
            browser_hash=browser_hash,
            organization_id=self.organization_id,
            user_id=self.user_id,
            expires_at=state_now() + timedelta(minutes=STATE_TTL_MINUTES),
        ))
        self.session.flush()
        return client.authorization_url(raw_state), raw_state

    def handle_oauth_callback(self, code: str, state: str) -> OAuthConnection:
        state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
        state_rec = self.session.get(TwilioOAuthState, state_hash)
        if not state_rec:
            raise ValueError("Invalid or unrecognized Twilio OAuth state.")
        if state_rec.consumed_at:
            raise ValueError("Twilio OAuth state has already been consumed.")
        exp = state_rec.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=state_now().tzinfo)
        if exp < state_now():
            raise ValueError("Twilio OAuth state expired. Please retry.")
        state_rec.consumed_at = state_now()

        org_id = state_rec.organization_id
        if not org_id:
            raise ValueError("Twilio OAuth state is not bound to an organization.")

        client = TwilioOAuthClient(self.session, org_id)
        token_data = client.exchange_code(code)
        access_token = token_data.get("access_token")
        refresh_token = token_data.get("refresh_token")
        if not access_token:
            raise TwilioAPIError("Twilio did not return an access token.", status_code=400)

        # Discover the account(s) this grant can access with the fresh token.
        account_label = "twilio-account"
        account_sid = ""
        try:
            resp = httpx.get(
                "https://api.twilio.com/2010-04-01/Accounts.json",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=20.0,
            )
            if resp.status_code < 400:
                accounts = (resp.json() or {}).get("accounts") or []
                if accounts:
                    first = accounts[0]
                    account_sid = str(first.get("sid") or "")
                    account_label = first.get("friendly_name") or account_sid or account_label
        except Exception as exc:
            logger.warning("Twilio account discovery failed during connect: %s", exc)

        conn = self.session.scalar(
            select(OAuthConnection).where(
                OAuthConnection.organization_id == org_id,
                OAuthConnection.provider == "twilio",
                OAuthConnection.account_email == account_label,
            )
        )
        if conn is None:
            conn = OAuthConnection(
                organization_id=org_id,
                user_id=state_rec.user_id,
                provider="twilio",
                account_email=account_label,
            )
            self.session.add(conn)

        conn.user_id = state_rec.user_id or conn.user_id
        conn.account_id = account_sid or conn.account_id
        conn.access_token_encrypted = encrypt_token(str(access_token))
        conn.access_token_expires_at = state_now() + timedelta(
            seconds=int(token_data.get("expires_in") or 3600)
        )
        if refresh_token:
            conn.refresh_token_encrypted = encrypt_token(str(refresh_token))
        conn.scopes = ["offline_access"] + (conn.scopes or [])
        conn.status = "connected"
        conn.error_message = None
        conn.updated_at = now()
        conn.connection_metadata = {
            **(conn.connection_metadata or {}),
            "account_sid": account_sid,
            "token_type": token_data.get("token_type"),
        }
        self.session.flush()
        return conn

    def get_connection_status(self) -> dict[str, Any]:
        conn = self._get_connection()
        if not conn or conn.status != "connected":
            return {"connected": False, "status": "not_connected"}
        metadata = conn.connection_metadata or {}
        return {
            "connected": True,
            "status": conn.status,
            "account_sid": metadata.get("account_sid") or conn.account_id,
            "account_email": conn.account_email,
            "scopes": conn.scopes or [],
            "expires_at": conn.access_token_expires_at.isoformat() if conn.access_token_expires_at else None,
            "error_message": conn.error_message,
        }

    def verify(self) -> dict:
        client = TwilioOAuthClient(self.session, self.organization_id or "")
        data = client.list_accounts()
        accounts = data.get("accounts") or []
        return {"verified": True, "accounts": [
            {"sid": a.get("sid"), "friendly_name": a.get("friendly_name"),
             "status": a.get("status")}
            for a in accounts[:20]
        ]}

    def disconnect(self) -> None:
        conn = self._get_connection()
        if conn:
            conn.status = "disconnected"
            conn.error_message = "Disconnected by user."
            conn.updated_at = now()
            self.session.flush()

    def _get_connection(self) -> OAuthConnection | None:
        if not self.organization_id:
            return None
        return self.session.scalar(
            select(OAuthConnection).where(
                OAuthConnection.organization_id == self.organization_id,
                OAuthConnection.provider == "twilio",
                OAuthConnection.status != "disconnected",
            ).order_by(OAuthConnection.created_at.desc())
        )
