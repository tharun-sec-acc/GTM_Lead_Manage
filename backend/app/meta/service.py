"""Meta OAuth orchestration: connect, asset discovery, channel provisioning."""

import hashlib
import json
import logging
import secrets
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import OAuthConnection, Organization, now
from app.auth.security import encrypt_token
from app.conversations.models import ConversationAccount
from app.conversations.service import upsert_account
from app.config import settings
from app.meta.client import MetaAPIError, MetaOAuthClient
from app.meta.models import MetaOAuthState, now as state_now

logger = logging.getLogger(__name__)

STATE_TTL_MINUTES = 15


class MetaService:
    def __init__(self, session: Session, organization_id: str | None = None,
                 user_id: str | None = None):
        self.session = session
        self.organization_id = organization_id
        self.user_id = user_id
        self.client = MetaOAuthClient()

    # ------------------------------------------------------------------ OAuth

    def generate_authorization_url(self, browser_hash: str,
                                   config_id: str | None = None) -> tuple[str, str]:
        raw_state = f"meta_state_{secrets.token_urlsafe(24)}"
        state_hash = hashlib.sha256(raw_state.encode("utf-8")).hexdigest()
        self.session.add(MetaOAuthState(
            state_hash=state_hash,
            browser_hash=browser_hash,
            organization_id=self.organization_id,
            user_id=self.user_id,
            expires_at=state_now() + timedelta(minutes=STATE_TTL_MINUTES),
        ))
        self.session.flush()
        return self.client.authorization_url(
            raw_state,
            config_id=config_id or settings.meta_oauth_config_id or None,
        ), raw_state

    def handle_oauth_callback(self, code: str, state: str) -> OAuthConnection:
        state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
        state_rec = self.session.get(MetaOAuthState, state_hash)
        if not state_rec:
            raise ValueError("Invalid or unrecognized Meta OAuth state.")
        if state_rec.consumed_at:
            raise ValueError("Meta OAuth state has already been consumed.")
        exp = state_rec.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=state_now().tzinfo)
        if exp < state_now():
            raise ValueError("Meta OAuth state expired. Please retry.")
        state_rec.consumed_at = state_now()

        org_id = state_rec.organization_id
        if not org_id:
            raise ValueError("Meta OAuth state is not bound to an organization.")

        # code -> short-lived token -> ~60 day token
        token_data = self.client.exchange_code(code)
        short_token = token_data.get("access_token")
        if not short_token:
            raise MetaAPIError("Meta did not return an access token.", status_code=400)
        try:
            long_data = self.client.exchange_long_lived(short_token)
            user_token = long_data.get("access_token") or short_token
            expires_in = int(long_data.get("expires_in") or 5184000)
        except MetaAPIError:
            user_token, expires_in = short_token, 3600

        # Discover Pages + linked Instagram professional accounts.
        pages = self.client.list_pages(user_token)

        conn = self.session.scalar(
            select(OAuthConnection).where(
                OAuthConnection.organization_id == org_id,
                OAuthConnection.provider == "meta",
                OAuthConnection.account_email == "meta-pages",
            )
        )
        if conn is None:
            conn = OAuthConnection(
                organization_id=org_id,
                user_id=state_rec.user_id,
                provider="meta",
                account_email="meta-pages",
            )
            self.session.add(conn)
        conn.user_id = state_rec.user_id or conn.user_id
        conn.access_token_encrypted = encrypt_token(str(user_token))
        conn.access_token_expires_at = state_now() + timedelta(seconds=expires_in)
        conn.refresh_token_encrypted = conn.refresh_token_encrypted or encrypt_token(str(user_token))
        granted = token_data.get("scope")
        conn.scopes = str(granted).split(",") if granted else conn.scopes or []
        conn.status = "connected"
        conn.error_message = None
        conn.updated_at = now()

        assets = self._provision_assets(pages)
        conn.connection_metadata = {
            "pages": [
                {"id": p.get("id"), "name": p.get("name"),
                 "instagram": (p.get("instagram_business_account") or {}).get("id")}
                for p in pages
            ],
            "assets": assets,
        }
        self.session.flush()
        return conn

    def _organization(self) -> Organization | None:
        if not self.organization_id:
            return None
        return self.session.get(Organization, self.organization_id)

    def _provision_assets(self, pages: list[dict]) -> dict[str, Any]:
        """Create/update ConversationAccount rows for Messenger + Instagram."""
        organization = self._organization()
        if organization is None:
            return {"messenger": [], "instagram": [], "whatsapp": []}
        assets: dict[str, Any] = {"messenger": [], "instagram": [], "whatsapp": []}
        for page in pages:
            page_id = page.get("id")
            page_token = page.get("access_token")
            page_name = page.get("name") or page_id
            if not page_id or not page_token:
                continue

            # Messenger: one account per Facebook Page.
            messenger = upsert_account(
                self.session,
                organization,
                channel="messenger",
                provider="meta",
                sender_id=str(page_id),
                display_name=f"{page_name} (Messenger)",
                credentials={"access_token": page_token, "page_id": str(page_id)},
                config={"page_name": page_name},
            )
            assets["messenger"].append({"account_id": messenger.id, "page_id": page_id})

            # Instagram professional account linked to the page.
            ig = page.get("instagram_business_account") or {}
            ig_id = ig.get("id")
            if ig_id:
                ig_account = upsert_account(
                    self.session,
                    organization,
                    channel="instagram",
                    provider="meta",
                    sender_id=str(ig_id),
                    display_name=f"@{ig.get('username') or ig_id} (Instagram)",
                    credentials={"access_token": page_token, "ig_user_id": str(ig_id)},
                    config={"page_id": str(page_id), "username": ig.get("username")},
                )
                assets["instagram"].append({"account_id": ig_account.id, "ig_user_id": str(ig_id)})
        return assets

    # --------------------------------------------------------- WhatsApp asset

    def register_whatsapp_asset(self, phone_number_id: str,
                                waba_id: str | None = None,
                                display_name: str | None = None) -> ConversationAccount:
        """Provision a WhatsApp Cloud API sender discovered via Embedded Signup
        or the Meta Business Manager, using the connected page/user token."""
        conn = self._get_meta_connection()
        if conn is None or conn.status != "connected":
            raise MetaAPIError("Meta is not connected for this organization.", status_code=401)
        user_token = self._decrypt(conn.access_token_encrypted)

        # Validate the phone number id against Graph and pick the best token:
        # try the user token first, then each stored page token.
        info = None
        token_used = user_token
        try:
            info = self.client.get_waba_phone_number(user_token, phone_number_id)
        except MetaAPIError:
            for page in (conn.connection_metadata or {}).get("pages", []):
                page_token = self._page_token_for(page.get("id"))
                if not page_token:
                    continue
                try:
                    info = self.client.get_waba_phone_number(page_token, phone_number_id)
                    token_used = page_token
                    break
                except MetaAPIError:
                    continue
        if info is None:
            raise MetaAPIError(
                "Could not verify that phone_number_id belongs to a WhatsApp Business "
                "Account accessible with the connected Meta account.", status_code=403,
            )

        organization = self._organization()
        if organization is None:
            raise MetaAPIError("Organization not found.", status_code=404)
        account = upsert_account(
            self.session,
            organization,
            channel="whatsapp",
            provider="meta",
            sender_id=str(info.get("id") or phone_number_id),
            display_name=display_name or info.get("verified_name") or info.get("display_phone_number"),
            credentials={
                "access_token": token_used,
                "phone_number_id": str(info.get("id") or phone_number_id),
                "waba_id": waba_id,
            },
            config={
                "display_phone_number": info.get("display_phone_number"),
                "quality_rating": info.get("quality_rating"),
                "source": "meta_oauth",
            },
        )
        return account

    # ----------------------------------------------------- embedded signup

    def complete_embedded_signup(
        self,
        code: str,
        *,
        waba_id: str | None = None,
        phone_number_id: str | None = None,
        display_name: str | None = None,
    ) -> dict:
        """Finish the Meta JavaScript SDK Embedded Signup flow.

        The caller is already authenticated and bound to an organization; the
        organization never comes from the client payload. The short-lived code
        is exchanged server-side so the app secret never reaches the browser.
        """
        if not self.organization_id:
            raise MetaAPIError("Organization is required.", status_code=400)
        if not (settings.meta_app_id and settings.meta_app_secret):
            raise MetaAPIError("Meta app credentials are not configured on the server.", status_code=503)
        if not phone_number_id and not waba_id:
            raise MetaAPIError(
                "Embedded Signup did not return a WhatsApp Business Account or phone number.",
                status_code=400,
            )
        token_data = self.client.exchange_code(code, redirect_uri="")
        short_token = token_data.get("access_token")
        if not short_token:
            raise MetaAPIError("Meta did not return an access token.", status_code=400)
        try:
            long_data = self.client.exchange_long_lived(short_token)
            user_token = long_data.get("access_token") or short_token
            expires_in = int(long_data.get("expires_in") or 5184000)
        except MetaAPIError:
            user_token, expires_in = short_token, 3600

        pages: list[dict] = []
        try:
            pages = self.client.list_pages(user_token)
        except MetaAPIError:
            # Embedded Signup consent may not include pages_show_list.
            pages = []

        conn = self.session.scalar(
            select(OAuthConnection).where(
                OAuthConnection.organization_id == self.organization_id,
                OAuthConnection.provider == "meta",
                OAuthConnection.account_email == "meta-pages",
            )
        )
        if conn is None:
            conn = OAuthConnection(
                organization_id=self.organization_id,
                user_id=self.user_id,
                provider="meta",
                account_email="meta-pages",
            )
            self.session.add(conn)
        conn.user_id = self.user_id or conn.user_id
        conn.access_token_encrypted = encrypt_token(str(user_token))
        conn.access_token_expires_at = state_now() + timedelta(seconds=expires_in)
        conn.refresh_token_encrypted = conn.refresh_token_encrypted or encrypt_token(str(user_token))
        granted = token_data.get("scope")
        conn.scopes = str(granted).split(",") if granted else conn.scopes or []
        conn.status = "connected"
        conn.error_message = None
        conn.updated_at = now()
        self.session.flush()

        assets = self._provision_assets(pages)
        whatsapp_accounts: list[dict] = []
        if phone_number_id:
            account = self.register_whatsapp_asset(
                phone_number_id, waba_id=waba_id, display_name=display_name
            )
            whatsapp_accounts.append({
                "account_id": account.id,
                "sender_id": account.sender_id,
                "display_name": account.display_name,
            })
        elif waba_id:
            numbers = self.client.list_phone_numbers(user_token, waba_id)
            if not numbers:
                raise MetaAPIError(
                    "No WhatsApp phone number was found for this Business Account.",
                    status_code=400,
                )
            for number in numbers:
                number_id = str(number.get("id") or "")
                if not number_id:
                    continue
                account = self.register_whatsapp_asset(
                    number_id,
                    waba_id=waba_id,
                    display_name=display_name or number.get("verified_name") or number.get("display_phone_number"),
                )
                whatsapp_accounts.append({
                    "account_id": account.id,
                    "sender_id": account.sender_id,
                    "display_name": account.display_name,
                })
        assets["whatsapp"] = [
            {"account_id": a["account_id"], "sender_id": a["sender_id"]}
            for a in whatsapp_accounts
        ]
        conn.connection_metadata = {
            "pages": [
                {"id": p.get("id"), "name": p.get("name"),
                 "instagram": (p.get("instagram_business_account") or {}).get("id")}
                for p in pages
            ],
            "assets": assets,
            "waba_id": waba_id,
            "flow": "embedded_signup",
        }
        self.session.flush()
        return {
            "status": "connected",
            "connection": self.get_connection_status(),
            "whatsapp_accounts": whatsapp_accounts,
        }

    def _get_meta_connection(self) -> OAuthConnection | None:
        if not self.organization_id:
            return None
        return self.session.scalar(
            select(OAuthConnection).where(
                OAuthConnection.organization_id == self.organization_id,
                OAuthConnection.provider == "meta",
                OAuthConnection.status != "disconnected",
            ).order_by(OAuthConnection.created_at.desc())
        )

    def _page_token_for(self, page_id: str | None) -> str | None:
        """Recover a page token by re-listing pages with the user token."""
        conn = self._get_meta_connection()
        if not conn or not conn.access_token_encrypted:
            return None
        user_token = self._decrypt(conn.access_token_encrypted)
        try:
            for page in self.client.list_pages(user_token):
                if str(page.get("id")) == str(page_id):
                    return page.get("access_token")
        except MetaAPIError:
            return None
        return None

    @staticmethod
    def _decrypt(blob: bytes | None) -> str:
        from app.auth.security import decrypt_token
        return decrypt_token(blob) if blob else ""

    # ------------------------------------------------------------- lifecycle

    def get_connection_status(self) -> dict:
        conn = self._get_meta_connection()
        if not conn or conn.status != "connected":
            return {"connected": False, "status": "not_connected"}
        metadata = conn.connection_metadata or {}
        return {
            "connected": True,
            "status": conn.status,
            "pages": metadata.get("pages", []),
            "assets": metadata.get("assets", {}),
            "scopes": conn.scopes or [],
            "expires_at": conn.access_token_expires_at.isoformat() if conn.access_token_expires_at else None,
            "error_message": conn.error_message,
        }

    def disconnect(self) -> None:
        conn = self._get_meta_connection()
        if conn:
            conn.status = "disconnected"
            conn.error_message = "Disconnected by user."
            conn.updated_at = now()
            self.session.flush()
            # Mark provisioned channel accounts disconnected too.
            for acc in self.session.scalars(
                select(ConversationAccount).where(
                    ConversationAccount.organization_id == self.organization_id,
                    ConversationAccount.provider == "meta",
                )
            ):
                acc.status = "disconnected"
                acc.last_error = "Meta OAuth disconnected."
            self.session.flush()
