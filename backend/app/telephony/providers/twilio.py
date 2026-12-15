"""Twilio adapter — Voice API via the existing OAuth 2.0 integration.

Auth resolution order:
1. ``OAuthConnection(provider="twilio")`` bearer token (api.twilio.com).
2. Tenant credentials ``account_sid`` + ``auth_token`` (classic REST auth).

Browser audio: Twilio Voice SDK access tokens are JWTs signed with an API
Key secret — OAuth bearer tokens cannot mint them. ``browser_credentials``
returns a working token only when ``api_key_sid``/``api_key_secret`` are
present in tenant credentials; otherwise ``browser_voice_sdk`` is False and
the UI must route audio through another provider (e.g. Asterisk/SIP.js).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy.orm import Session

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

TWILIO_API = "https://api.twilio.com/2010-04-01"
TWILIO_V2010_HOST = "api.twilio.com"


class TwilioVoiceAdapter:
    provider = "twilio"
    display_name = "Twilio"

    def __init__(self, session: Session, organization_id: str,
                 credentials: dict[str, Any] | None = None):
        self.session = session
        self.org_id = organization_id
        self.creds = credentials or {}
        # Phase 3: Provider resilience
        self._circuit_breaker = get_circuit_breaker(
            f"twilio_{organization_id}",
            CircuitBreakerConfig(failure_threshold=5, recovery_timeout=60.0)
        )
        self._retry_config = RetryConfig(
            max_attempts=3,
            initial_delay=1.0,
            max_delay=30.0,
            exponential_base=2.0,
            jitter=True,
        )

    # ------------------------------------------------------------- auth ----
    def _oauth_token(self) -> str | None:
        try:
            from app.twilio.client import TwilioOAuthClient, TwilioAPIError
            client = TwilioOAuthClient(self.session, self.org_id)
            if client.is_connected():
                return client.get_access_token()
        except Exception:
            return None
        return None

    def _account_sid(self) -> str:
        sid = (self.creds.get("account_sid") or "").strip()
        if sid:
            return sid
        # OAuth: discover the first subaccount/account visible to the grant.
        token = self._oauth_token()
        if not token:
            raise ProviderError("Twilio credentials are not configured.",
                                category="credentials_missing")
        resp = httpx.get(
            f"{TWILIO_API}/Accounts.json",
            headers={"Authorization": f"Bearer {token}"}, timeout=15.0)
        if resp.status_code >= 400:
            raise ProviderError(f"Twilio account lookup failed ({resp.status_code}).",
                                category="auth_failed", status_code=resp.status_code)
        accounts = resp.json().get("accounts", [])
        if not accounts:
            raise ProviderError("Twilio OAuth grant exposes no accounts.",
                                category="auth_failed")
        self._discovered_sid = accounts[0]["sid"]
        return self._discovered_sid

    def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        sid = self._account_sid()
        token = self._oauth_token()
        headers = kwargs.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        else:
            auth_token = (self.creds.get("auth_token") or "").strip()
            if not auth_token:
                raise ProviderError("Twilio auth_token missing.",
                                    category="credentials_missing")
            headers["Authorization"] = "Basic " + base64.b64encode(
                f"{sid}:{auth_token}".encode()).decode()
        url = f"{TWILIO_API}/Accounts/{sid}{path}"

        def _make_request():
            try:
                resp = httpx.request(method, url, headers=headers, timeout=20.0, **kwargs)
            except httpx.HTTPError as exc:
                raise ProviderError(f"Twilio request failed: {exc}",
                                    category="network_error") from exc
            try:
                data = resp.json()
            except ValueError:
                data = {"raw": resp.text[:500]}
            if resp.status_code >= 400:
                msg = data.get("message") or f"HTTP {resp.status_code}"
                raise ProviderError(f"Twilio error: {msg}",
                                    category="provider_rejected",
                                    provider_code=str(data.get("code", "")) or None,
                                    status_code=resp.status_code)
            return data

        # Phase 3: Provider resilience with circuit breaker and retry
        try:
            return self._circuit_breaker.call(
                lambda: retry_with_backoff(_make_request, self._retry_config)
            )
        except Exception as exc:
            # Circuit breaker open or retry exhausted
            if "Circuit breaker" in str(exc):
                raise ProviderError(
                    f"Twilio service temporarily unavailable: {exc}",
                    category="service_unavailable"
                ) from exc
            raise

    # --------------------------------------------------------- lifecycle ---
    def verify_credentials(self) -> dict[str, Any]:
        try:
            account = self._request("GET", "")
            return {"ok": True, "account_sid": account.get("sid"),
                    "account_name": account.get("friendly_name")}
        except ProviderError as exc:
            return {"ok": False, "error": str(exc), "category": exc.category}

    def health_check(self) -> dict[str, Any]:
        try:
            self._request("GET", ".json")
            return {"ok": True}
        except ProviderError as exc:
            return {"ok": False, "error": str(exc), "category": exc.category}

    # ------------------------------------------------------------ numbers --
    def list_numbers(self) -> list[dict[str, Any]]:
        out = []
        page = self._request("GET", "/IncomingPhoneNumbers.json?PageSize=100")
        for n in page.get("incoming_phone_numbers", []):
            out.append({
                "provider_number_id": n["sid"], "e164": n.get("phone_number"),
                "country": (n.get("iso_country") or "").upper(),
                "number_type": "local", "friendly_name": n.get("friendly_name"),
                "capabilities": [c for c, v in (n.get("capabilities") or {}).items() if v],
            })
        return out

    def search_numbers(self, *, country: str | None = None,
                       area_code: str | None = None,
                       limit: int = 10) -> list[dict[str, Any]]:
        params = {"PageSize": min(limit, 50)}
        if country:
            params["IsoCountry"] = country.upper()
        if area_code:
            params["Contains"] = area_code
        page = self._request("GET", "/AvailablePhoneNumbers/US/Local.json?"
                             + urlencode(params))
        return [{
            "provider_number_id": n["phone_number"], "e164": n["phone_number"],
            "country": country or "US", "number_type": "local",
            "friendly_name": n.get("friendly_name"),
            "monthly_cost": n.get("price"),
        } for n in page.get("available_phone_numbers", [])[:limit]]

    def provision_number(self, *, country: str, number_type: str = "local",
                         area_code: str | None = None) -> dict[str, Any]:
        # Purchasing a number spends real money — this method exists for the
        # managed-calling path and MUST only run behind the commercial gate.
        raise UnsupportedCapability(
            "number_purchase (requires managed-calling activation and explicit approval)")

    def release_number(self, provider_number_id: str) -> dict[str, Any]:
        raise UnsupportedCapability(
            "number_release (managed-calling path only; use Twilio console for BYOC)")

    # -------------------------------------------------------------- calls --
    def initiate_call(self, *, to_number: str, from_number: str,
                      metadata: dict[str, Any] | None = None) -> CallLeg:
        """Server-initiated outbound call via Calls.json + TwiML.

        For browser-initiated audio the Voice SDK uses ``browser_credentials``
        and places the call client-side; this method covers click-to-call
        bridging / server-dialed flows.
        """
        meta = metadata or {}
        status_cb = meta.get("status_callback_url")
        twiml_url = meta.get("twiml_url")
        if not twiml_url:
            raise ProviderError(
                "Twilio outbound calls require a TwiML URL (metadata['twiml_url']).",
                category="config_missing")
        data = {"To": to_number, "From": from_number, "Url": twiml_url}
        if status_cb:
            data["StatusCallback"] = status_cb
            data["StatusCallbackEvent"] = "initiated ringing answered completed"
        result = self._request("POST", "/Calls.json", data=data)
        return CallLeg(
            provider_call_id=result["sid"],
            status="initiated",
            raw={"status": result.get("status"), "duration": result.get("duration")},
        )

    def hangup_call(self, provider_call_id: str) -> dict[str, Any]:
        result = self._request("POST", f"/Calls/{provider_call_id}.json",
                               data={"Status": "completed"})
        return {"provider_call_id": provider_call_id,
                "status": result.get("status")}

    def get_call_status(self, provider_call_id: str) -> dict[str, Any]:
        return self._request("GET", f"/Calls/{provider_call_id}.json")

    # ------------------------------------------------------- browser media --
    def browser_credentials(self) -> dict[str, Any]:
        sid = (self.creds.get("api_key_sid") or "").strip()
        secret = (self.creds.get("api_key_secret") or "").strip()
        account_sid = (self.creds.get("account_sid") or "").strip()
        identity = f"agent_{self.org_id[:8]}"
        if sid and secret and account_sid:
            now = int(time.time())
            payload = {
                "jti": f"{sid}-{now}",
                "iss": sid,
                "sub": account_sid,
                "exp": now + 3600,
                "nbf": now - 10,
                "grants": {"identity": identity,
                           "voice": {"outgoing": {"application_sid":
                                   self.creds.get("twiml_app_sid") or ""}}},
            }
            token = jwt.encode(payload, secret, algorithm="HS256")
            return {
                "mode": "twilio_voice_sdk",
                "token": token,
                "identity": identity,
                "simulated": False,
                "browser_voice_sdk": True,
            }
        return {
            "mode": "unavailable",
            "browser_voice_sdk": False,
            "simulated": False,
            "reason": ("Twilio Voice SDK tokens require api_key_sid + "
                       "api_key_secret in tenant credentials; the OAuth "
                       "bearer token alone cannot mint Voice grants."),
        }

    # ------------------------------------------------------------- webhooks -
    def verify_webhook(self, *, headers: dict[str, str],
                       body: bytes, url: str) -> bool:
        """Twilio request validation: HMAC-SHA1 of url + sorted POST params."""
        auth_token = (self.creds.get("auth_token") or "").strip()
        signature = headers.get("x-twilio-signature", "")
        if not auth_token or not signature:
            return False
        try:
            params = dict(httpx.QueryParams(body.decode()))
        except Exception:
            params = {}
        payload = url + "".join(f"{k}{params[k]}" for k in sorted(params))
        expected = base64.b64encode(
            hmac.new(auth_token.encode(), payload.encode(),
                     hashlib.sha1).digest()).decode()
        return hmac.compare_digest(expected, signature)

    _STATUS_MAP = {
        "queued": "initiated", "initiated": "initiated", "ringing": "ringing",
        "in-progress": "in_progress", "answered": "in_progress",
        "completed": "completed", "busy": "busy", "failed": "failed",
        "no-answer": "no_answer", "canceled": "cancelled",
    }

    def normalize_event(self, *, body: bytes,
                        content_type: str) -> list[NormalizedEvent]:
        try:
            params = dict(httpx.QueryParams(body.decode()))
        except Exception:
            return []
        call_sid = params.get("CallSid")
        if not call_sid:
            return []
        raw_status = params.get("CallStatus", "")
        duration = params.get("CallDuration") or params.get("DialCallDuration")
        return [NormalizedEvent(
            provider=self.provider,
            provider_call_id=call_sid,
            provider_event_id=params.get("CallSid") + ":" + raw_status,
            event=raw_status or "status",
            status=self._STATUS_MAP.get(raw_status, "failed"),
            direction="inbound" if params.get("Direction") == "inbound" else "outbound",
            from_number=params.get("From"),
            to_number=params.get("To"),
            duration_seconds=int(duration) if duration and duration.isdigit() else None,
            answered_seconds=(int(params["DialCallDuration"])
                              if params.get("DialCallDuration", "").isdigit() else None),
            hangup_cause=params.get("SipResponseCode"),
            sip_response_code=(int(params["SipResponseCode"])
                               if params.get("SipResponseCode", "").isdigit() else None),
            error_code=params.get("ErrorCode"),
            error_message=params.get("ErrorMessage"),
            recording_url=(f"https://api.twilio.com/2010-04-01/Accounts/"
                           f"{self._account_sid()}/Recordings/{params['RecordingSid']}.json"
                           if params.get("RecordingSid") else None),
            raw={k: v for k, v in params.items()
                 if k not in ("RecordingUrl",)},
        )]
