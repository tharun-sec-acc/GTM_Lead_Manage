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

META_DEFAULT_VERSION = "v23.0"


class ChannelNotConfigured(RuntimeError):
    """The channel has no connected sending identity."""


class SendingDisabled(RuntimeError):
    """The deployment disabled outbound messaging."""


class ProviderError(RuntimeError):
    """The provider rejected the message or could not be reached."""


class WhatsAppApiError(ProviderError):
    """Meta Graph API error with structured code/subcode for classification."""

    def __init__(self, message: str, *, code: int | None = None,
                 subcode: int | None = None, fbtrace_id: str | None = None):
        super().__init__(message)
        self.code = code
        self.subcode = subcode
        self.fbtrace_id = fbtrace_id


# Bounded classification of Meta error codes (developers.facebook.com error-codes).
_WHATSAPP_ERROR_KINDS = {
    131047: "reengagement_required",   # outside the 24h customer-service window
    131026: "recipient_unreachable",   # not a WhatsApp user / invalid number
    131030: "recipient_unreachable",   # recipient not in allowed list (dev)
    130429: "rate_limited",
    131056: "rate_limited",            # pair rate limit
    131051: "unsupported_type",
    131049: "template_paused",         # marketing template paused for quality
    132000: "template_invalid",
    368: "temporarily_blocked",
    190: "token_invalid",
    102: "token_invalid",
}


def whatsapp_error_kind(exc: BaseException) -> str | None:
    """Return a bounded error kind for WhatsAppApiError, else None."""
    if isinstance(exc, WhatsAppApiError) and exc.code in _WHATSAPP_ERROR_KINDS:
        return _WHATSAPP_ERROR_KINDS[exc.code]
    return None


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
        url = f"{self._base_url()}/{self.phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": preview_url, "body": body},
        }
        return self._post(url, payload)

    def send_template(self, to: str, template_name: str, language: str = "en",
                      components: list | None = None) -> dict:
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        url = f"{self._base_url()}/{self.phone_number_id}/messages"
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

    def send_interactive(self, to: str, interactive: dict) -> dict:
        """Send an interactive message (buttons, list, CTA URL/call, product)."""
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        url = f"{self._base_url()}/{self.phone_number_id}/messages"
        return self._post(url, {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "interactive",
            "interactive": interactive,
        })

    def send_media(self, to: str, media_type: str, media: dict, *, caption: str | None = None) -> dict:
        """Send image/document/audio/video. ``media`` is {"id": ...} or {"link": ...}."""
        if media_type not in ("image", "document", "audio", "video", "sticker"):
            raise ProviderError(f"Unsupported WhatsApp media type '{media_type}'.")
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        url = f"{self._base_url()}/{self.phone_number_id}/messages"
        block: dict = dict(media)
        if caption and media_type in ("image", "document", "video"):
            block["caption"] = caption[:1024]
        return self._post(url, {
            "messaging_product": "whatsapp",
            "to": to,
            "type": media_type,
            media_type: block,
        })

    def send_reaction(self, to: str, message_id: str, emoji: str) -> dict:
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        url = f"{self._base_url()}/{self.phone_number_id}/messages"
        return self._post(url, {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "reaction",
            "reaction": {"message_id": message_id, "emoji": emoji},
        })

    def send_location(self, to: str, *, latitude: float, longitude: float,
                      name: str | None = None, address: str | None = None) -> dict:
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        url = f"{self._base_url()}/{self.phone_number_id}/messages"
        location: dict = {"latitude": str(latitude), "longitude": str(longitude)}
        if name:
            location["name"] = name[:1000]
        if address:
            location["address"] = address[:1000]
        return self._post(url, {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "location",
            "location": location,
        })

    def send_contacts(self, to: str, contacts: list[dict]) -> dict:
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        url = f"{self._base_url()}/{self.phone_number_id}/messages"
        return self._post(url, {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "contacts",
            "contacts": contacts,
        })

    def mark_as_read(self, message_id: str, *, typing: bool = False) -> dict | None:
        """Mark an inbound message read; optionally show the typing indicator."""
        if not self.configured or not message_id:
            return None
        url = f"{self._base_url()}/{self.phone_number_id}/messages"
        payload: dict = {
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": message_id,
        }
        if typing:
            payload["typing_indicator"] = {"type": "text"}
        try:
            return self._post(url, payload)
        except ProviderError:
            # Read receipts are best-effort — never fail message ingestion on them.
            logger.warning("WhatsApp mark-as-read failed for %s", message_id)
            return None

    def get_media_url(self, media_id: str) -> dict:
        """Resolve an inbound media id to its temporary download URL."""
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        data = self._request("GET", f"{self._base_url()}/{media_id}")
        url = data.get("url")
        if not url:
            raise ProviderError("Meta returned no media URL.")
        return {"url": url, "mime_type": data.get("mime_type"), "file_size": data.get("file_size")}

    def download_media(self, media_id: str) -> tuple[bytes, str | None]:
        """Download inbound media bytes. Returns (content, mime_type)."""
        info = self.get_media_url(media_id)
        try:
            response = httpx.get(
                info["url"],
                headers={"Authorization": f"Bearer {self.access_token}"},
                timeout=30.0,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"WhatsApp media download failed: {exc}") from exc
        if response.status_code >= 400:
            raise ProviderError(f"WhatsApp media download error {response.status_code}.")
        return response.content, info.get("mime_type")

    def upload_media(self, content: bytes, mime_type: str, file_name: str) -> str:
        """Upload media to Meta's CDN; returns the media id usable in send_media."""
        if not self.configured:
            raise ChannelNotConfigured(
                "WhatsApp needs a phone-number id and a Cloud API access token for this organization."
            )
        url = f"{self._base_url()}/{self.phone_number_id}/media"
        try:
            response = httpx.post(
                url,
                headers={"Authorization": f"Bearer {self.access_token}"},
                data={"messaging_product": "whatsapp", "type": mime_type},
                files={"file": (file_name, content, mime_type)},
                timeout=60.0,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"WhatsApp media upload failed: {exc}") from exc
        self._raise_for_status(response)
        media_id = (response.json() or {}).get("id")
        if not media_id:
            raise ProviderError("Meta did not return a media id.")
        return str(media_id)

    def _base_url(self) -> str:
        return f"https://graph.facebook.com/{self.version}"

    def _request(self, method: str, url: str, **kwargs) -> dict:
        try:
            response = httpx.request(
                method,
                url,
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Content-Type": "application/json",
                },
                timeout=20.0,
                **kwargs,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"WhatsApp request failed: {exc}") from exc
        self._raise_for_status(response)
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderError("WhatsApp returned an unreadable response.") from exc

    def _post(self, url: str, payload: dict) -> dict:
        data = self._request("POST", url, json=payload)
        messages = data.get("messages") or []
        contacts = data.get("contacts") or []
        return {
            "provider": "whatsapp",
            "message_id": str(messages[0].get("id")) if messages else None,
            "contacts": contacts or None,
            "raw": data,
        }

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        code = subcode = None
        fbtrace = None
        detail = response.text[:300]
        try:
            err = response.json().get("error") or {}
            detail = err.get("message") or detail
            code = err.get("code")
            subcode = err.get("error_subcode")
            fbtrace = err.get("fbtrace_id")
        except ValueError:
            pass
        raise WhatsAppApiError(
            f"WhatsApp API error {response.status_code}: {detail}",
            code=code, subcode=subcode, fbtrace_id=fbtrace,
        )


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

    def delete_template(self, template_id: str) -> dict:
        """Delete a message template by its Meta template id."""
        if not re.fullmatch(r"[0-9]{1,40}", template_id or ""):
            raise ProviderError("Invalid WhatsApp template id.")
        return self._request("DELETE", f"{self.url}/{template_id}")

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


class MetaMessagingClient:
    """Sends Messenger and Instagram DM replies via the Meta Send API.

    ``sender_id`` is the Facebook Page id (Messenger) or Instagram professional
    account id; both accept the page access token issued by Facebook Login.
    """

    def __init__(self, sender_id: str | None, access_token: str | None, channel: str):
        self.sender_id = sender_id or ""
        self.access_token = access_token or ""
        self.channel = channel  # "messenger" | "instagram"
        self.version = META_DEFAULT_VERSION

    @property
    def configured(self) -> bool:
        return bool(self.sender_id and self.access_token)

    def send(self, to: str, body: str) -> dict:
        if not self.configured:
            raise ChannelNotConfigured(
                f"{self.channel.title()} needs a connected Meta account for this organization."
            )
        url = f"https://graph.facebook.com/{self.version}/{self.sender_id}/messages"
        try:
            response = httpx.post(
                url,
                params={"access_token": self.access_token},
                json={
                    "recipient": {"id": to},
                    "message": {"text": body[:2000]},
                    "messaging_type": "RESPONSE",
                },
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Meta messaging request failed: {exc}") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400 or (isinstance(data, dict) and data.get("error")):
            err = (data.get("error") or {}) if isinstance(data, dict) else {}
            raise ProviderError(
                f"Meta messaging error {response.status_code}: "
                f"{err.get('message') or response.text[:300]}"
            )
        message_id = str((data.get("message_id") or "")) or None
        return {"provider": self.channel, "message_id": message_id, "raw": data}
