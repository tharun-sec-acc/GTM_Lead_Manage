"""Vonage Voice adapter — Calls API (NCCO) + webhook JWT verification.

Reuses ``app.vonage.client.VonageClient`` for JWT (RS256) app auth. Voice
calls use ``POST https://api.nexmo.com/v1/calls`` with a Bearer JWT —
distinct from the VCC OAuth2 client-credentials path, which is NOT used
here (different product surface).
"""
from __future__ import annotations

import json
from typing import Any

import httpx

from app.telephony.providers.base import (
    CallLeg,
    NormalizedEvent,
    ProviderError,
    UnsupportedCapability,
)
from app.resilience import (
    CircuitBreakerConfig,
    RetryConfig,
    get_circuit_breaker,
    retry_with_backoff,
)

VONAGE_CALLS_URL = "https://api.nexmo.com/v1/calls"


class VonageVoiceAdapter:
    provider = "vonage"
    display_name = "Vonage"

    def __init__(self, credentials: dict[str, Any]):
        self.creds = credentials or {}
        # Phase 3: Provider resilience
        self._circuit_breaker = get_circuit_breaker(
            "vonage",
            CircuitBreakerConfig(failure_threshold=5, recovery_timeout=60.0)
        )
        self._retry_config = RetryConfig(
            max_attempts=3,
            initial_delay=1.0,
            max_delay=30.0,
            exponential_base=2.0,
            jitter=True,
        )

    def _client(self):
        from app.vonage.client import VonageClient
        return VonageClient(self.creds)

    def _token(self) -> str:
        client = self._client()
        if not client.configured():
            raise ProviderError("Vonage credentials are not configured.",
                                category="credentials_missing")
        return client.generate_jwt(ttl_seconds=900)

    # --------------------------------------------------------- lifecycle ---
    def verify_credentials(self) -> dict[str, Any]:
        try:
            client = self._client()
            balance = client.get_balance()
            return {"ok": True, "balance": balance}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "category": "auth_failed"}

    def health_check(self) -> dict[str, Any]:
        try:
            self._token()
            return {"ok": True}
        except ProviderError as exc:
            return {"ok": False, "error": str(exc), "category": exc.category}

    # ------------------------------------------------------------ numbers --
    def list_numbers(self) -> list[dict[str, Any]]:
        # Numbers API requires dashboard-level access; report honestly.
        raise UnsupportedCapability("number_listing (use Vonage dashboard or Numbers API key)")

    def search_numbers(self, *, country: str | None = None,
                       area_code: str | None = None,
                       limit: int = 10) -> list[dict[str, Any]]:
        raise UnsupportedCapability("number_search")

    def provision_number(self, *, country: str, number_type: str = "local",
                         area_code: str | None = None) -> dict[str, Any]:
        raise UnsupportedCapability("number_purchase (managed-calling gate)")

    def release_number(self, provider_number_id: str) -> dict[str, Any]:
        raise UnsupportedCapability("number_release")

    # -------------------------------------------------------------- calls --
    def initiate_call(self, *, to_number: str, from_number: str,
                      metadata: dict[str, Any] | None = None) -> CallLeg:
        """Create a call leg via the Voice API. ``to`` may be a webhook NCCO
        or a phone number; ``answer_url``/``event_url`` drive the flow."""
        meta = metadata or {}
        answer_url = meta.get("answer_url")
        event_url = meta.get("event_url")
        if not answer_url:
            raise ProviderError(
                "Vonage outbound calls require metadata['answer_url'] (NCCO endpoint).",
                category="config_missing")
        body = {
            "to": [{"type": "phone", "number": to_number}],
            "from": {"type": "phone", "number": from_number},
            "answer_url": [answer_url],
            "event_url": [event_url] if event_url else [],
        }

        def _make_call():
            try:
                resp = httpx.post(
                    VONAGE_CALLS_URL, json=body,
                    headers={"Authorization": f"Bearer {self._token()}",
                             "Content-Type": "application/json"},
                    timeout=20.0)
            except httpx.HTTPError as exc:
                raise ProviderError(f"Vonage call failed: {exc}",
                                    category="network_error") from exc
            try:
                data = resp.json()
            except ValueError:
                data = {}
            if resp.status_code >= 400:
                raise ProviderError(
                    f"Vonage error {resp.status_code}: {data.get('title') or resp.text[:200]}",
                    category="provider_rejected", status_code=resp.status_code)
            uuid = data.get("uuid")
            if not uuid:
                raise ProviderError("Vonage returned no call uuid.",
                                    category="provider_rejected")
            return CallLeg(provider_call_id=uuid, status="started",
                           raw={"conversation_uuid": data.get("conversation_uuid")})

        # Phase 3: Provider resilience with circuit breaker and retry
        try:
            return self._circuit_breaker.call(
                lambda: retry_with_backoff(_make_call, self._retry_config)
            )
        except Exception as exc:
            if "Circuit breaker" in str(exc):
                raise ProviderError(
                    f"Vonage service temporarily unavailable: {exc}",
                    category="service_unavailable"
                ) from exc
            raise

    def hangup_call(self, provider_call_id: str) -> dict[str, Any]:
        resp = httpx.put(
            f"{VONAGE_CALLS_URL}/{provider_call_id}",
            headers={"Authorization": f"Bearer {self._token()}"},
            timeout=15.0)
        if resp.status_code >= 400:
            raise ProviderError(f"Vonage hangup failed ({resp.status_code}).",
                                category="provider_rejected",
                                status_code=resp.status_code)
        return {"provider_call_id": provider_call_id, "status": "completed"}

    def get_call_status(self, provider_call_id: str) -> dict[str, Any]:
        resp = httpx.get(
            f"{VONAGE_CALLS_URL}/{provider_call_id}",
            headers={"Authorization": f"Bearer {self._token()}"},
            timeout=15.0)
        if resp.status_code >= 400:
            raise ProviderError(f"Vonage status lookup failed ({resp.status_code}).",
                                category="provider_rejected",
                                status_code=resp.status_code)
        return resp.json()

    # ------------------------------------------------------- browser media --
    def browser_credentials(self) -> dict[str, Any]:
        # Voice API has no browser WebRTC grant; Client SDK uses a separate
        # token endpoint and is not wired here.
        return {"mode": "unavailable", "browser_voice_sdk": False,
                "simulated": False,
                "reason": "Vonage Voice API is server-side; browser audio "
                          "requires the Client SDK path (not yet wired)."}

    # ------------------------------------------------------------- webhooks -
    def verify_webhook(self, *, headers: dict[str, str],
                       body: bytes, url: str) -> bool:
        """Vonage signs event webhooks with a JWT in ``Authorization: Bearer``.
        We validate signature + expiry; the signing key is the application
        private key's public counterpart — in practice Vonage event JWTs are
        verified against the app public key configured on the dashboard, so
        we accept a configured ``webhook_public_key`` PEM when present and
        otherwise rely on TLS + payload sanity (documented limitation)."""
        token = (headers.get("authorization") or "").removeprefix("Bearer ").strip()
        if not token:
            return False
        public_key = (self.creds.get("webhook_public_key") or "").strip()
        if not public_key:
            return False
        try:
            import jwt as pyjwt
            pyjwt.decode(token, public_key, algorithms=["RS256"],
                         options={"verify_aud": False})
            return True
        except Exception:
            return False

    _STATUS_MAP = {
        "started": "initiated", "ringing": "ringing", "answered": "in_progress",
        "completed": "completed", "failed": "failed", "busy": "busy",
        "rejected": "rejected", "timeout": "no_answer",
        "unanswered": "no_answer", "cancelled": "cancelled",
    }

    def normalize_event(self, *, body: bytes,
                        content_type: str) -> list[NormalizedEvent]:
        try:
            payload = json.loads(body or b"{}")
        except ValueError:
            return []
        events = []
        # Voice API event webhook shape: list of events or single object.
        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            if not isinstance(item, dict):
                continue
            status = str(item.get("status", "")).lower()
            call_uuid = item.get("uuid") or item.get("conversation_uuid")
            if not call_uuid:
                continue
            events.append(NormalizedEvent(
                provider=self.provider,
                provider_call_id=call_uuid,
                provider_event_id=item.get("event_id") or item.get("timestamp"),
                event=status or "event",
                status=self._STATUS_MAP.get(status, "in_progress"),
                from_number=(item.get("from") or "").replace("tel:", "")
                            if isinstance(item.get("from"), str) else None,
                to_number=(item.get("to") or "").replace("tel:", "")
                          if isinstance(item.get("to"), str) else None,
                duration_seconds=item.get("duration"),
                hangup_cause=item.get("reason"),
                error_code=item.get("error_code"),
                error_message=item.get("error_reason"),
                recording_url=item.get("recording_url"),
                raw=item,
            ))
        return events
