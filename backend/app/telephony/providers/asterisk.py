"""Asterisk adapter — self-hosted PBX via ARI (Asterisk REST Interface).

ARI is the application-control surface: originate channels, bridge, hangup,
recordings. Browser audio uses SIP.js against the Asterisk WSS endpoint —
ARI does NOT proxy RTP. ARI/AMI must never be publicly exposed; this adapter
assumes an internal or VPN-restricted ARI endpoint.
"""
from __future__ import annotations

import base64
from typing import Any

import httpx

from app.telephony.providers.base import (
    CallLeg,
    NormalizedEvent,
    ProviderError,
    UnsupportedCapability,
)


class AsteriskAdapter:
    provider = "asterisk"
    display_name = "Asterisk (self-hosted)"

    def __init__(self, config: dict[str, Any]):
        self.config = config or {}

    @property
    def ari_url(self) -> str:
        return (self.config.get("ari_url")
                or "http://asterisk:8088").rstrip("/")

    @property
    def ari_user(self) -> str:
        return self.config.get("ari_username") or "insightpilots"

    @property
    def ari_password(self) -> str:
        return self.config.get("ari_password") or ""

    @property
    def ws_url(self) -> str:
        return self.config.get("ws_url") or "wss://asterisk.example.com/ws"

    def _auth(self) -> str:
        if not self.ari_password:
            raise ProviderError("ASTERISK_ARI_PASSWORD is not configured.",
                                category="credentials_missing")
        return "Basic " + base64.b64encode(
            f"{self.ari_user}:{self.ari_password}".encode()).decode()

    def _request(self, method: str, path: str, **kwargs) -> Any:
        try:
            resp = httpx.request(method, f"{self.ari_url}{path}",
                                 headers={"Authorization": self._auth()},
                                 timeout=15.0, **kwargs)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Asterisk ARI unreachable: {exc}",
                                category="network_error") from exc
        if resp.status_code >= 400:
            raise ProviderError(f"Asterisk ARI error {resp.status_code}: "
                                f"{resp.text[:200]}",
                                category="provider_rejected",
                                status_code=resp.status_code)
        if resp.content:
            try:
                return resp.json()
            except ValueError:
                return resp.text
        return {}

    # --------------------------------------------------------- lifecycle ---
    def verify_credentials(self) -> dict[str, Any]:
        try:
            info = self._request("GET", "/ari/api-docs/resources.json")
            return {"ok": True, "resources": list((info or {}).keys())[:10]}
        except ProviderError as exc:
            return {"ok": False, "error": str(exc), "category": exc.category}

    def health_check(self) -> dict[str, Any]:
        try:
            self._request("GET", "/ari/asterisk/info")
            return {"ok": True}
        except ProviderError as exc:
            return {"ok": False, "error": str(exc), "category": exc.category}

    # ------------------------------------------------------------ numbers --
    def list_numbers(self) -> list[dict[str, Any]]:
        # Numbers live in PJSIP endpoint config / SIP trunks, not ARI.
        raise UnsupportedCapability("number_listing (managed via SIP trunk config)")

    def search_numbers(self, *, country: str | None = None,
                       area_code: str | None = None,
                       limit: int = 10) -> list[dict[str, Any]]:
        raise UnsupportedCapability("number_search")

    def provision_number(self, *, country: str, number_type: str = "local",
                         area_code: str | None = None) -> dict[str, Any]:
        raise UnsupportedCapability("number_purchase")

    def release_number(self, provider_number_id: str) -> dict[str, Any]:
        raise UnsupportedCapability("number_release")

    # -------------------------------------------------------------- calls --
    def initiate_call(self, *, to_number: str, from_number: str,
                      metadata: dict[str, Any] | None = None) -> CallLeg:
        """Originate a channel: browser WebRTC endpoint ↔ PSTN via trunk.

        ``endpoint`` is the SIP.js contact (e.g. ``sip:agent_123@pbx``) stored
        in metadata; ``context``/``extension`` come from the dialplan.
        """
        meta = metadata or {}
        endpoint = meta.get("endpoint")
        if not endpoint:
            raise ProviderError(
                "Asterisk originate requires metadata['endpoint'] (browser SIP contact).",
                category="config_missing")
        app_args = meta.get("app_args") or ""
        body = {
            "endpoint": endpoint,
            "extension": meta.get("extension") or "outbound",
            "context": meta.get("context") or "from-internal",
            "priority": int(meta.get("priority") or 1),
            "channelId": meta.get("channel_id"),
            "appArgs": app_args,
            "variables": {
                "TO_NUMBER": to_number,
                "FROM_NUMBER": from_number,
                "CALLER_ID(num)": from_number,
                **{f"IP_{k}": str(v) for k, v in
                   (meta.get("variables") or {}).items()},
            },
        }
        body = {k: v for k, v in body.items() if v is not None}
        try:
            resp = httpx.post(f"{self.ari_url}/ari/channels", json=body,
                              headers={"Authorization": self._auth()},
                              params={"app": meta.get("app") or "insightpilots"},
                              timeout=15.0)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Asterisk originate failed: {exc}",
                                category="network_error") from exc
        if resp.status_code >= 400:
            raise ProviderError(f"Asterisk originate error {resp.status_code}: "
                                f"{resp.text[:200]}", category="provider_rejected",
                                status_code=resp.status_code)
        try:
            data = resp.json()
        except ValueError:
            data = {}
        channel_id = data.get("id")
        if not channel_id:
            raise ProviderError("Asterisk returned no channel id.",
                                category="provider_rejected")
        return CallLeg(provider_call_id=channel_id, status="down",
                       sip_call_id=channel_id, raw=data)

    def hangup_call(self, provider_call_id: str) -> dict[str, Any]:
        self._request("DELETE", f"/ari/channels/{provider_call_id}")
        return {"provider_call_id": provider_call_id, "status": "completed"}

    def get_call_status(self, provider_call_id: str) -> dict[str, Any]:
        return self._request("GET", f"/ari/channels/{provider_call_id}")

    def set_hold(self, provider_call_id: str, *, on_hold: bool) -> dict[str, Any]:
        """Music-on-hold via ARI channel hold."""
        return self._request(
            "POST", f"/ari/channels/{provider_call_id}/hold",
            json={"hold": bool(on_hold)})

    def transfer_call(self, provider_call_id: str, target: str) -> dict[str, Any]:
        """Blind transfer via AMI Redirect into the policy-checked
        ``transfer-dial`` dialplan context (internal ext or PSTN trunk)."""
        from app.telephony import ami
        return ami.blind_transfer(provider_call_id, target)

    def get_recording(self, provider_call_id: str) -> dict[str, Any]:
        """Fetch ARI recording metadata for a channel (if one exists)."""
        try:
            return self._request(
                "GET", f"/ari/recordings/stored/{provider_call_id}.wav")
        except ProviderError:
            return {}

    # ------------------------------------------------------- browser media --
    def browser_credentials(self) -> dict[str, Any]:
        return {
            "mode": "sipjs",
            "ws_url": self.ws_url,
            "username": f"agent_{self.org_id[:8]}",
            "ice_servers": self.config.get("ice_servers") or [],
            "simulated": False,
            "browser_voice_sdk": True,
        }

    # ------------------------------------------------------------- webhooks -
    def verify_webhook(self, *, headers: dict[str, str],
                       body: bytes, url: str) -> bool:
        # ARI pushes events over its WebSocket, not HTTP webhooks. HTTP
        # endpoints (if any) are protected by network isolation + optional
        # shared secret header.
        secret = (self.config.get("webhook_secret") or "").strip()
        if not secret:
            return True  # network-isolated ARI is the trust boundary
        return hmac_compare(headers.get("x-ari-secret", ""), secret)

    def normalize_event(self, *, body: bytes,
                        content_type: str) -> list[NormalizedEvent]:
        # ARI events arrive via WebSocket; normalize the common Stasis/Channel
        # JSON shapes when delivered over HTTP for testing/replay.
        import json
        try:
            payload = json.loads(body or b"{}")
        except ValueError:
            return []
        channel = payload.get("channel") or {}
        channel_id = channel.get("id") or payload.get("channel_id")
        if not channel_id:
            return []
        state = str(payload.get("state") or payload.get("type", "")).lower()
        status_map = {"up": "answered", "ring": "ringing", "ringing": "ringing",
                      "down": "completed", "hangup": "completed",
                      "destroy": "completed"}
        return [NormalizedEvent(
            provider=self.provider,
            provider_call_id=channel_id,
            provider_event_id=payload.get("timestamp") or payload.get("id"),
            event=state or "event",
            status=status_map.get(state.split(".")[-1], "in_progress"),
            from_number=(channel.get("caller") or {}).get("number"),
            to_number=(channel.get("connected") or {}).get("number"),
            sip_response_code=channel.get("dialplan", {}).get("priority"),
            raw=payload,
        )]


def hmac_compare(a: str, b: str) -> bool:
    import hmac as _hmac
    return _hmac.compare_digest(a.encode(), b.encode())
