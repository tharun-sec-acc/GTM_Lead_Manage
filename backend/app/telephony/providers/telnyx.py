"""Telnyx adapter — Call Control API v2.

BYO credentials: ``api_key`` (Bearer). Optional ``connection_id`` /
``connection_active`` webhook fields. Webhook authenticity uses Telnyx's
Ed25519 signature (``telnyx-signature-ed25519`` + timestamp headers)
verified with the account public key when ``webhook_public_key`` is
configured; otherwise verification fails closed.
"""
from __future__ import annotations

import base64
import json
import time
from typing import Any

import httpx

from app.telephony.providers.base import (
    CallLeg,
    NormalizedEvent,
    ProviderError,
    UnsupportedCapability,
)

TELNYX_API = "https://api.telnyx.com/v2"


class TelnyxAdapter:
    provider = "telnyx"
    display_name = "Telnyx"

    def __init__(self, credentials: dict[str, Any]):
        self.creds = credentials or {}

    def _api_key(self) -> str:
        key = (self.creds.get("api_key") or "").strip()
        if not key:
            raise ProviderError("Telnyx api_key is not configured.",
                                category="credentials_missing")
        return key

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key()}",
                "Content-Type": "application/json"}

    def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        try:
            resp = httpx.request(method, f"{TELNYX_API}{path}",
                                 headers=self._headers(), timeout=20.0, **kwargs)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Telnyx request failed: {exc}",
                                category="network_error") from exc
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if resp.status_code >= 400:
            errs = data.get("errors") or [{}]
            detail = errs[0].get("detail") or f"HTTP {resp.status_code}"
            raise ProviderError(f"Telnyx error: {detail}",
                                category="provider_rejected",
                                provider_code=str(errs[0].get("code", "")) or None,
                                status_code=resp.status_code)
        return data

    # --------------------------------------------------------- lifecycle ---
    def verify_credentials(self) -> dict[str, Any]:
        try:
            data = self._request("GET", "/balance")
            return {"ok": True, "balance": data.get("data", {}).get("balance")}
        except ProviderError as exc:
            return {"ok": False, "error": str(exc), "category": exc.category}

    def health_check(self) -> dict[str, Any]:
        try:
            self._request("GET", "/balance")
            return {"ok": True}
        except ProviderError as exc:
            return {"ok": False, "error": str(exc), "category": exc.category}

    # ------------------------------------------------------------ numbers --
    def list_numbers(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/phone_numbers?page[size]=100")
        return [{
            "provider_number_id": n.get("id"),
            "e164": n.get("phone_number"),
            "country": (n.get("country_iso_alpha2") or "").upper(),
            "number_type": "local",
            "capabilities": n.get("features") or [],
        } for n in (data.get("data") or [])]

    def search_numbers(self, *, country: str | None = None,
                       area_code: str | None = None,
                       limit: int = 10) -> list[dict[str, Any]]:
        params = {"filter[country_code]": (country or "US").upper(),
                  "filter[limit]": min(limit, 50)}
        if area_code:
            params["filter[national_destination_code]"] = area_code
        data = self._request("GET", "/available_phone_numbers?"
                             + "&".join(f"{k}={v}" for k, v in params.items()))
        return [{
            "provider_number_id": n.get("phone_number"),
            "e164": n.get("phone_number"),
            "country": country or "US", "number_type": "local",
            "monthly_cost": (n.get("cost_information") or {}).get("monthly_cost"),
        } for n in (data.get("data") or [])[:limit]]

    def provision_number(self, *, country: str, number_type: str = "local",
                         area_code: str | None = None) -> dict[str, Any]:
        raise UnsupportedCapability(
            "number_purchase (managed-calling gate)")

    def release_number(self, provider_number_id: str) -> dict[str, Any]:
        raise UnsupportedCapability("number_release (managed-calling gate)")

    # -------------------------------------------------------------- calls --
    def initiate_call(self, *, to_number: str, from_number: str,
                      metadata: dict[str, Any] | None = None) -> CallLeg:
        meta = metadata or {}
        connection_id = meta.get("connection_id") or self.creds.get("connection_id")
        client_state = meta.get("client_state") or ""
        if not connection_id:
            raise ProviderError(
                "Telnyx calls require a connection_id (Call Control connection).",
                category="config_missing")
        body = {
            "connection_id": connection_id,
            "to": to_number,
            "from": from_number,
            "client_state": client_state,
        }
        for key in ("webhook_url", "webhook_url_method"):
            if meta.get(key):
                body[key] = meta[key]
        data = self._request("POST", "/calls", json=body)
        call = data.get("data") or {}
        call_control_id = call.get("call_control_id")
        if not call_control_id:
            raise ProviderError("Telnyx returned no call_control_id.",
                                category="provider_rejected")
        return CallLeg(provider_call_id=call_control_id,
                       status=call.get("call_state") or "new",
                       raw={"call_leg_id": call.get("call_leg_id")})

    def hangup_call(self, provider_call_id: str) -> dict[str, Any]:
        self._request("POST", f"/calls/{provider_call_id}/actions/hangup",
                      json={})
        return {"provider_call_id": provider_call_id, "status": "hangup"}

    def get_call_status(self, provider_call_id: str) -> dict[str, Any]:
        return self._request("GET", f"/calls/{provider_call_id}")

    # ------------------------------------------------------- browser media --
    def browser_credentials(self) -> dict[str, Any]:
        # Telnyx WebRTC uses a separate credential connection + TS SDK;
        # not wired — report honestly.
        return {"mode": "unavailable", "browser_voice_sdk": False,
                "simulated": False,
                "reason": "Telnyx WebRTC client requires a credential "
                          "connection (not yet provisioned)."}

    # ------------------------------------------------------------- webhooks -
    def verify_webhook(self, *, headers: dict[str, str],
                       body: bytes, url: str) -> bool:
        """Ed25519 signature over ``timestamp|body`` per Telnyx docs."""
        public_key_b64 = (self.creds.get("webhook_public_key") or "").strip()
        signature_b64 = (headers.get("telnyx-signature-ed25519") or "").strip()
        timestamp = (headers.get("telnyx-timestamp") or "").strip()
        if not (public_key_b64 and signature_b64 and timestamp):
            return False
        # Replay window: 5 minutes
        try:
            if abs(time.time() - int(timestamp)) > 300:
                return False
        except ValueError:
            return False
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import (
                Ed25519PublicKey)
            from cryptography.hazmat.primitives.serialization import (
                Encoding, PublicFormat)
            pub = Ed25519PublicKey.from_public_bytes(
                base64.b64decode(public_key_b64))
            pub.verify(base64.b64decode(signature_b64),
                       f"{timestamp}|".encode() + body)
            return True
        except Exception:
            return False

    _STATUS_MAP = {
        "new": "initiated", "ongoing": "in_progress", "answered": "in_progress",
        "hangup": "completed", "completed": "completed", "busy": "busy",
        "no_answer": "no_answer", "failed": "failed", "rejected": "rejected",
    }

    def normalize_event(self, *, body: bytes,
                        content_type: str) -> list[NormalizedEvent]:
        try:
            payload = json.loads(body or b"{}")
        except ValueError:
            return []
        data = payload.get("data") or {}
        event_type = str(payload.get("data", {}).get("event_type", ""))
        call = data.get("payload") if isinstance(data.get("payload"), dict) else data
        call_control_id = call.get("call_control_id") or data.get("call_control_id")
        if not call_control_id:
            return []
        call_state = str(call.get("call_state", "")).lower()
        direction = str(call.get("direction", "")).lower() or None
        dur = call.get("call_duration")
        return [NormalizedEvent(
            provider=self.provider,
            provider_call_id=call_control_id,
            provider_event_id=data.get("id") or call.get("call_session_id"),
            event=event_type or call_state or "event",
            status=self._STATUS_MAP.get(call_state, "in_progress"),
            direction=direction if direction in ("inbound", "outbound") else None,
            from_number=call.get("from"),
            to_number=call.get("to"),
            duration_seconds=int(dur) if isinstance(dur, (int, str)) and str(dur).isdigit() else None,
            hangup_cause=call.get("hangup_cause"),
            error_code=str(call.get("hangup_cause_code", "")) or None,
            recording_url=call.get("recording_url"),
            raw={"event_type": event_type, "payload": call},
        )]
