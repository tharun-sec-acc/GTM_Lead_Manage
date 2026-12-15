"""Meta/Facebook OAuth 2.0 client + Graph API helpers.

One Facebook Login authorization covers the Meta product family used by the
omnichannel inbox:

* WhatsApp Business Cloud API (``whatsapp_business_management``,
  ``whatsapp_business_messaging``)
* Messenger Platform (``pages_messaging``, ``pages_manage_metadata``,
  ``pages_show_list``)
* Instagram Messaging (``instagram_manage_messages`` via the linked
  professional account)
* Business asset discovery (``business_management``)

Tokens: short-lived user token -> long-lived user token (~60 days) ->
non-expiring Page access tokens derived per Facebook Page.
"""

import logging
from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

META_DIALOG_URL = "https://www.facebook.com"
META_TOKEN_URL = "https://graph.facebook.com/oauth/access_token"

# Scopes requested during Facebook Login. business_management is needed to
# enumerate WABAs/phone numbers; whatsapp scopes enable Cloud API messaging.
DEFAULT_OAUTH_SCOPES = (
    "pages_show_list,pages_messaging,pages_manage_metadata,"
    "instagram_manage_messages,business_management,"
    "whatsapp_business_management,whatsapp_business_messaging"
)


class MetaAPIError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None,
                 error_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


def _graph_base() -> str:
    return f"https://graph.facebook.com/{settings.meta_graph_version}"


class MetaOAuthClient:
    def __init__(self, access_token: str | None = None):
        self.access_token = access_token

    # ------------------------------- OAuth ---------------------------------

    def authorization_url(self, state: str, *, config_id: str | None = None) -> str:
        client_id = (settings.meta_app_id or "").strip()
        if not client_id:
            raise ValueError("META_APP_ID is not configured.")
        params = {
            "client_id": client_id,
            "redirect_uri": settings.meta_oauth_redirect_uri,
            "state": state,
            "response_type": "code",
            "scope": settings.meta_oauth_scopes or DEFAULT_OAUTH_SCOPES,
        }
        # Embedded Signup (WhatsApp) uses a configuration_id instead of scope.
        if config_id:
            params["config_id"] = config_id
            params.pop("scope", None)
        return f"{META_DIALOG_URL}/dialog/oauth?{urlencode(params)}"

    def exchange_code(self, code: str, redirect_uri: str | None = None) -> dict:
        """authorization_code -> short-lived user access token.

        ``redirect_uri=None`` sends the configured OAuth redirect URI (redirect
        flow). Pass ``redirect_uri=""`` for the JavaScript SDK Embedded Signup
        code exchange, which does not send a redirect URI.
        """
        params = {
            "client_id": (settings.meta_app_id or "").strip(),
            "client_secret": (settings.meta_app_secret or "").strip(),
            "code": code,
        }
        resolved_redirect = settings.meta_oauth_redirect_uri if redirect_uri is None else redirect_uri
        if resolved_redirect:
            params["redirect_uri"] = resolved_redirect
        try:
            response = httpx.get(
                META_TOKEN_URL,
                params=params,
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise MetaAPIError(f"Meta token exchange failed: {exc}", status_code=502) from exc
        return self._json_or_raise(response, "Meta token exchange")

    def exchange_long_lived(self, short_token: str) -> dict:
        """Short-lived user token -> ~60 day user token."""
        try:
            response = httpx.get(
                META_TOKEN_URL,
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": (settings.meta_app_id or "").strip(),
                    "client_secret": (settings.meta_app_secret or "").strip(),
                    "fb_exchange_token": short_token,
                },
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise MetaAPIError(f"Meta long-lived token exchange failed: {exc}", status_code=502) from exc
        return self._json_or_raise(response, "Meta long-lived token exchange")

    # ------------------------------- Graph ---------------------------------

    def graph_get(self, path: str, *, token: str | None = None,
                  params: dict | None = None) -> dict:
        url = path if path.startswith("http") else f"{_graph_base()}/{path.lstrip('/')}"
        try:
            response = httpx.get(
                url,
                params={**(params or {}), "access_token": token or self.access_token},
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise MetaAPIError(f"Meta Graph request failed: {exc}", status_code=502) from exc
        return self._json_or_raise(response, f"Meta GET {path}")

    def debug_token(self, token: str) -> dict:
        app_token = (
            f"{(settings.meta_app_id or '').strip()}|{(settings.meta_app_secret or '').strip()}"
        )
        return self.graph_get(
            "debug_token",
            token=app_token,
            params={"input_token": token},
        ).get("data", {})

    # --------------------------- asset discovery ---------------------------

    def list_pages(self, user_token: str) -> list[dict]:
        """Facebook Pages the user granted, with non-expiring page tokens."""
        data = self.graph_get(
            "me/accounts",
            token=user_token,
            params={"fields": "id,name,access_token,instagram_business_account{id,username}",
                    "limit": 100},
        )
        return data.get("data") or []

    def list_phone_numbers(self, token: str, waba_id: str) -> list[dict]:
        data = self.graph_get(
            f"{waba_id}/phone_numbers",
            token=token,
            params={"fields": "id,display_phone_number,verified_name,quality_rating,code_verification_status"},
        )
        return data.get("data") or []

    def get_waba_phone_number(self, token: str, phone_number_id: str) -> dict:
        return self.graph_get(
            phone_number_id,
            token=token,
            params={"fields": "id,display_phone_number,verified_name,quality_rating"},
        )

    # ------------------------------ messaging -------------------------------

    def send_messenger_message(self, page_id: str, page_token: str,
                               recipient_id: str, text: str) -> dict:
        return self._send_page_message(page_id, page_token, recipient_id, {"text": text})

    def send_instagram_message(self, ig_user_id: str, page_token: str,
                               recipient_id: str, text: str) -> dict:
        return self._send_page_message(ig_user_id, page_token, recipient_id, {"text": text})

    def _send_page_message(self, sender_id: str, page_token: str,
                           recipient_id: str, message: dict) -> dict:
        try:
            response = httpx.post(
                f"{_graph_base()}/{sender_id}/messages",
                params={"access_token": page_token},
                json={"recipient": {"id": recipient_id}, "message": message},
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise MetaAPIError(f"Meta message send failed: {exc}", status_code=502) from exc
        return self._json_or_raise(response, "Meta message send")

    @staticmethod
    def _json_or_raise(response: httpx.Response, context: str) -> dict:
        try:
            data = response.json()
        except ValueError:
            data = {"raw": response.text[:500]}
        if response.status_code >= 400 or (isinstance(data, dict) and data.get("error")):
            err = data.get("error") or {}
            message = err.get("message") or response.text[:300]
            raise MetaAPIError(
                f"{context} failed: {message}",
                status_code=response.status_code,
                error_code=err.get("code"),
            )
        return data if isinstance(data, dict) else {"data": data}
