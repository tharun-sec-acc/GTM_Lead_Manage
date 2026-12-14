"""Vonage (Ericsson) API client.

Vonage does not offer a user-consent OAuth flow for its core APIs; it uses:

* **JWT (RS256)** — signed with the application's private key, ``iss`` =
  application_id. Used as ``Authorization: Bearer <jwt>`` for api.nexmo.com,
  Voice, SMS and Messages APIs.
* **OAuth2 client_credentials** — for Vonage Contact Center (VCC) and CAMARA
  APIs: POST {region}.cc.vonage.com/Auth/connect/token or
  api.nexmo.com/oauth2/token.
* **HTTP Basic (api_key:api_secret)** — for legacy REST endpoints such as
  account balance.

Credentials are supplied per-workspace through the tenant-integration vault
(``application_id``, ``api_key``, ``api_secret``, ``private_key`` PEM).
"""

import logging
import time
import uuid
from typing import Any

import httpx
import jwt

logger = logging.getLogger(__name__)

VONAGE_API_BASE = "https://api.nexmo.com"
VONAGE_REST_BASE = "https://rest.nexmo.com"
VONAGE_MESSAGES_URL = f"{VONAGE_API_BASE}/v1/messages"

# VCC regional token endpoints (OAuth2 client_credentials)
VCC_TOKEN_ENDPOINTS = {
    "emea": "https://emea.cc.vonage.com/Auth/connect/token",
    "nam": "https://nam.cc.vonage.com/Auth/connect/token",
    "apac": "https://apac.cc.vonage.com/Auth/connect/token",
}


class VonageAPIError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class VonageClient:
    """Per-workspace Vonage client built from saved tenant credentials."""

    def __init__(self, credentials: dict[str, str]):
        self.application_id = (credentials.get("application_id") or "").strip()
        self.api_key = (credentials.get("api_key") or "").strip()
        self.api_secret = (credentials.get("api_secret") or "").strip()
        # Private key PEM may arrive with literal \n escapes from JSON storage.
        self.private_key = (credentials.get("private_key") or "").replace("\\n", "\n")
        self.region = (credentials.get("region") or "emea").strip().lower()

    @property
    def configured(self) -> bool:
        return bool(self.application_id and self.api_key and self.api_secret)

    # ------------------------------- auth ----------------------------------

    def generate_jwt(self, ttl_seconds: int = 900) -> str:
        """RS256 application JWT accepted by Vonage Voice/SMS/Messages APIs."""
        if not self.application_id or not self.private_key:
            raise VonageAPIError(
                "Vonage JWT auth needs application_id and private_key credentials."
            )
        now_ts = int(time.time())
        payload = {
            "application_id": self.application_id,
            "iat": now_ts,
            "exp": now_ts + ttl_seconds,
            "jti": str(uuid.uuid4()),
        }
        try:
            return jwt.encode(payload, self.private_key, algorithm="RS256")
        except Exception as exc:
            raise VonageAPIError(f"Could not sign Vonage JWT: {exc}") from exc

    def vcc_access_token(self, scope: str = "*") -> str:
        """OAuth2 client_credentials token for Vonage Contact Center APIs."""
        endpoint = VCC_TOKEN_ENDPOINTS.get(self.region, VCC_TOKEN_ENDPOINTS["emea"])
        try:
            response = httpx.post(
                endpoint,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.api_key,
                    "client_secret": self.api_secret,
                    "scope": scope,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise VonageAPIError(f"Vonage VCC token request failed: {exc}", status_code=502) from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400 or not data.get("access_token"):
            raise VonageAPIError(
                f"Vonage VCC token rejected ({response.status_code}): "
                f"{data.get('error_description') or response.text[:300]}",
                status_code=response.status_code,
            )
        return str(data["access_token"])

    # ------------------------------- verify ---------------------------------

    def get_balance(self) -> dict:
        """Account balance via legacy REST basic auth — cheap connectivity check."""
        try:
            response = httpx.get(
                f"{VONAGE_REST_BASE}/account/get-balance",
                auth=(self.api_key, self.api_secret),
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise VonageAPIError(f"Vonage balance check failed: {exc}", status_code=502) from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400:
            raise VonageAPIError(
                f"Vonage auth failed ({response.status_code}): {data.get('error-text') or response.text[:300]}",
                status_code=response.status_code,
            )
        return data

    # ------------------------------- messaging ------------------------------

    def send_sms(self, *, from_number: str, to: str, text: str) -> dict:
        """Send SMS via the Messages API (JWT bearer auth)."""
        if not from_number:
            raise VonageAPIError("A Vonage sender number is required.")
        token = self.generate_jwt()
        try:
            response = httpx.post(
                VONAGE_MESSAGES_URL,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={
                    "message_type": "text",
                    "channel": "sms",
                    "to": to,
                    "from": from_number,
                    "text": text[:1600],
                },
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            raise VonageAPIError(f"Vonage SMS request failed: {exc}", status_code=502) from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400:
            title = ""
            if isinstance(data, dict):
                title = ((data.get("title") or "") + " " +
                         "; ".join(d.get("detail", "") for d in (data.get("detail") or []))).strip()
            raise VonageAPIError(
                f"Vonage SMS error {response.status_code}: {title or response.text[:300]}",
                status_code=response.status_code,
            )
        return {"message_uuid": (data or {}).get("message_uuid"), "raw": data}

    # ------------------------------ voice (VCC) -----------------------------

    def vcc_request(self, method: str, path: str, scope: str = "*", **kwargs) -> dict:
        """Authenticated call to a Vonage Contact Center regional API."""
        token = self.vcc_access_token(scope)
        base = VCC_TOKEN_ENDPOINTS[self.region].rsplit("/Auth/connect/token", 1)[0]
        try:
            response = httpx.request(
                method,
                f"{base}{path}",
                headers={"Authorization": f"Bearer {token}"},
                timeout=20.0,
                **kwargs,
            )
        except httpx.HTTPError as exc:
            raise VonageAPIError(f"Vonage VCC request failed: {exc}", status_code=502) from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400:
            raise VonageAPIError(
                f"Vonage VCC error {response.status_code}: {response.text[:300]}",
                status_code=response.status_code,
            )
        return data if isinstance(data, dict) else {"data": data}
