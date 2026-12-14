"""Provider registry + per-tenant adapter resolution."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.telephony.providers.base import (
    TelephonyProviderAdapter,
    UnsupportedCapability,
)
from app.telephony.providers.simulator import SimulatorAdapter
from app.telephony.providers.twilio import TwilioVoiceAdapter
from app.telephony.providers.vonage import VonageVoiceAdapter
from app.telephony.providers.telnyx import TelnyxAdapter
from app.telephony.providers.asterisk import AsteriskAdapter

# Static capability matrix — what each adapter can actually do today.
# The frontend reads this via /telephony/providers and hides unsupported UI.
CAPABILITIES: dict[str, dict[str, bool]] = {
    "simulator": {
        "outbound_calls": True, "inbound_calls": True, "browser_audio": True,
        "hold": False, "transfer": False, "recording": False,
        "transcription": False, "number_search": True,
        "number_provision": True, "number_release": True,
        "webhook_events": True, "call_control": True,
        "real_pstn": False, "simulated": True,
    },
    "twilio": {
        "outbound_calls": True, "inbound_calls": True,
        "browser_audio": "conditional",   # requires api_key_sid/secret
        "hold": True, "transfer": True, "recording": True,
        "transcription": True, "number_search": True,
        "number_provision": False, "number_release": False,
        "webhook_events": True, "call_control": True,
        "real_pstn": True, "simulated": False,
    },
    "vonage": {
        "outbound_calls": True, "inbound_calls": True,
        "browser_audio": False, "hold": False, "transfer": False,
        "recording": True, "transcription": False, "number_search": False,
        "number_provision": False, "number_release": False,
        "webhook_events": True, "call_control": True,
        "real_pstn": True, "simulated": False,
    },
    "telnyx": {
        "outbound_calls": True, "inbound_calls": True,
        "browser_audio": False, "hold": True, "transfer": True,
        "recording": True, "transcription": False, "number_search": True,
        "number_provision": False, "number_release": False,
        "webhook_events": True, "call_control": True,
        "real_pstn": True, "simulated": False,
    },
    "asterisk": {
        "outbound_calls": True, "inbound_calls": True,
        "browser_audio": True,   # via SIP.js + WSS
        "hold": True, "transfer": True, "recording": True,
        "transcription": False, "number_search": False,
        "number_provision": False, "number_release": False,
        "webhook_events": "ari_events", "call_control": True,
        "real_pstn": True, "simulated": False,
    },
}

# Providers backed by tenant BYO credentials or OAuth connections.
CREDENTIAL_PROVIDERS = {"twilio", "vonage", "telnyx"}


def list_providers() -> list[dict[str, Any]]:
    return [{"provider": key, "display_name": _display_name(key),
             "capabilities": caps}
            for key, caps in CAPABILITIES.items()]


def _display_name(provider: str) -> str:
    return {
        "simulator": "Development Simulator",
        "twilio": "Twilio",
        "vonage": "Vonage",
        "telnyx": "Telnyx",
        "asterisk": "Asterisk (self-hosted)",
    }.get(provider, provider)


def resolve_adapter(session: Session, org_id: str,
                    provider: str | None = None,
                    *, allow_simulator: bool = True) -> TelephonyProviderAdapter:
    """Resolve the adapter for a tenant.

    ``provider=None`` uses the org's configured telephony provider.
    The simulator is only returned when explicitly allowed AND the caller
    opted in — production code paths pass ``allow_simulator=False`` unless
    the org explicitly selected it.
    """
    if provider is None:
        provider = _org_provider(session, org_id)

    if provider == "simulator":
        from app.telephony.providers.base import ProviderError
        if not allow_simulator:
            raise ProviderError("Simulator is disabled in this context.",
                                category="simulator_disabled")
        return SimulatorAdapter(org_id)

    if provider == "asterisk":
        from app.config import settings
        cfg = {
            "ari_url": getattr(settings, "asterisk_ari_url", ""),
            "ari_username": getattr(settings, "asterisk_ari_username", ""),
            "ari_password": getattr(settings, "asterisk_ari_password", ""),
            "ws_url": getattr(settings, "asterisk_ws_url", ""),
            "ice_servers": getattr(settings, "telephony_ice_servers", []) or [],
            "webhook_secret": getattr(settings, "asterisk_webhook_secret", ""),
        }
        return AsteriskAdapter(cfg)

    if provider in CREDENTIAL_PROVIDERS:
        creds = _tenant_credentials(session, org_id, provider)
        if provider == "twilio":
            return TwilioVoiceAdapter(session, org_id, creds)
        if provider == "vonage":
            return VonageVoiceAdapter(creds)
        if provider == "telnyx":
            return TelnyxAdapter(creds)

    from app.telephony.providers.base import ProviderError
    raise ProviderError(f"Unknown telephony provider: {provider}",
                        category="unknown_provider")


def _org_provider(session: Session, org_id: str) -> str:
    from app.telephony.models import TelephonySetting
    from sqlalchemy import select
    row = session.scalar(
        select(TelephonySetting.provider)
        .where(TelephonySetting.organization_id == org_id))
    return row or "mock"


def _tenant_credentials(session: Session, org_id: str,
                        provider: str) -> dict[str, Any]:
    """Merge tenant BYO credentials with env fallbacks."""
    creds: dict[str, Any] = {}
    try:
        from app.tenant_integrations.service import get_tenant_credential
        creds.update(get_tenant_credential(session, org_id, provider) or {})
    except Exception:
        pass
    # env fallbacks
    from app.config import settings
    prefix = provider.upper()
    for key in ("API_KEY", "AUTH_TOKEN", "ACCOUNT_SID", "API_KEY_SID",
                "API_KEY_SECRET", "CONNECTION_ID", "WEBHOOK_PUBLIC_KEY",
                "APPLICATION_ID", "PRIVATE_KEY", "REGION", "FROM_NUMBER"):
        val = getattr(settings, f"{prefix}_{key.lower()}", "")
        if val:
            creds.setdefault(key.lower(), val)
    return creds
