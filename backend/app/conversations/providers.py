"""WhatsApp Business Cloud API and configurable SMS transports.

Sending is only reachable through the conversation service, which enforces
consent, the master kill switch and per-channel configuration. Nothing here
uses unofficial WhatsApp Web automation.
"""

import logging
import re

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

META_DEFAULT_VERSION = "v21.0"


class ChannelNotConfigured(RuntimeError):
    """The channel has no connected sending identity."""


class SendingDisabled(RuntimeError):
    """The deployment disabled outbound messaging."""


class ProviderError(RuntimeError):
    """The provider rejected the message or could not be reached."""


def whatsapp_app_configured() -> bool:
    return bool(settings.meta_app_id and settings.meta_app_secret)


class WhatsAppClient:
    """Meta WhatsApp Business Cloud API sender."""

    def __init__(self, phone_number_id: str | None, access_token: str | None, *, version: str | None = None):
        self.phone_number_id = phone_number_id or ""
        self.access_token = access_token or ""
        self.version = version or settings.meta_graph_version or META_DEFAULT_VERSION

    @property
    def configured(self) -> bool:
        return bool(self.phone_number_id and self.access_token)

    def send_text(self, to: str, body: str, *, preview_url: bool = False) -> dict:
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        url = f"https://graph.facebook.com/{self.version}/{self.phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": preview_url, "body": body},
        }
        return self._post(url, payload)

    def send_template(self, to: str, template_name: str, language: str = "en", components: list | None = None) -> dict:
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        url = f"https://graph.facebook.com/{self.version}/{self.phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language},
                "components": components or [],
            },
        }
        return self._post(url, payload)

    def _post(self, url: str, payload: dict) -> dict:
        try:
            response = httpx.post(
                url,
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"WhatsApp request failed: {exc}") from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("error", {}).get("message")
            except ValueError:
                detail = response.text[:300]
            raise ProviderError(f"WhatsApp API error {response.status_code}: {detail}")
        data = response.json()
        messages = data.get("messages") or []
        return {
            "provider": "whatsapp",
            "message_id": str(messages[0].get("id")) if messages else None,
            "raw": data,
        }


class WhatsAppManagementClient:
    """Manage templates through a workspace-owned WhatsApp Business Account."""

    def __init__(self, waba_id: str, access_token: str):
        self.version = settings.meta_graph_version or META_DEFAULT_VERSION
        if not re.fullmatch(r"[0-9]{1,40}", waba_id) or not access_token or not re.fullmatch(r"v[0-9]+\.[0-9]+", self.version):
            raise ChannelNotConfigured("Add a WhatsApp Business Account ID and access token in workspace integrations.")
        self.url = f"https://graph.facebook.com/{self.version}/{waba_id}/message_templates"
        self.headers = {"Authorization": f"Bearer {access_token}"}

    def list_templates(self, *, name: str | None = None, language: str | None = None) -> list[dict]:
        params: dict[str, str | int] = {
            "limit": 50 if name else 1,
            "fields": "id,name,language,status,quality_score",
        }
        if name:
            params["name"] = name
        if language:
            params["language"] = language
        data = self._request("GET", params=params).get("data")
        if not isinstance(data, list) or any(not isinstance(template, dict) for template in data):
            raise ProviderError("Meta returned an unexpected template response.")
        return data

    def create_template(self, payload: dict) -> dict:
        return self._request("POST", json=payload)

    def _request(self, method: str, **kwargs) -> dict:
        try:
            response = httpx.request(method, self.url, headers=self.headers, timeout=10.0, **kwargs)
        except httpx.HTTPError as exc:
            raise ProviderError("Meta could not be reached or did not respond in time.") from exc
        if response.status_code in {401, 403}:
            raise ProviderError("Meta denied access. Check the token and its WhatsApp Business Management permissions.")
        if response.status_code == 429:
            raise ProviderError("Meta rate-limited this workspace. Wait before trying again.")
        if not response.is_success:
            raise ProviderError("Meta could not complete the template request. Check WhatsApp Manager for details.")
        try:
            result = response.json()
        except ValueError as exc:
            raise ProviderError("Meta returned an unreadable response.") from exc
        if not isinstance(result, dict) or "error" in result:
            raise ProviderError("Meta returned an unexpected response.")
        return result


class SmsClient:
    """Provider-agnostic SMS sender driven by per-account JSON configuration.

    ``config`` holds ``endpoint``, ``sender_id``, ``auth_header`` and, optionally,
    ``payload_template`` keys. Providers that need a bespoke shape are handled by
    registering a different adapter rather than hardcoding vendor logic here.
    """

    def __init__(self, config: dict | None, api_key: str | None):
        self.config = config or {}
        self.api_key = api_key or ""

    @property
    def configured(self) -> bool:
        return bool(self.config.get("endpoint") and self.api_key and self.config.get("sender_id"))

    def send(self, to: str, body: str) -> dict:
        if not self.configured:
            raise ChannelNotConfigured(
                "SMS needs an endpoint, a sender id and an API key for this organization."
            )
        endpoint = self.config["endpoint"]
        headers = {"Content-Type": "application/json"}
        header_name = self.config.get("auth_header") or "Authorization"
        headers[header_name] = (
            self.api_key if header_name.lower() != "authorization" else f"Bearer {self.api_key}"
        )
        payload = {
            "to": to,
            "sender": self.config["sender_id"],
            "message": body,
        }
        if isinstance(self.config.get("extra"), dict):
            payload.update(self.config["extra"])
        try:
            response = httpx.post(endpoint, headers=headers, json=payload, timeout=20.0)
        except httpx.HTTPError as exc:
            raise ProviderError(f"SMS request failed: {exc}") from exc
        if response.status_code >= 400:
            raise ProviderError(f"SMS provider error {response.status_code}: {response.text[:300]}")
        try:
            data = response.json()
        except ValueError:
            data = {}
        return {
            "provider": "sms",
            "message_id": str(data.get("id") or data.get("message_id") or "") or None,
            "raw": data,
        }
