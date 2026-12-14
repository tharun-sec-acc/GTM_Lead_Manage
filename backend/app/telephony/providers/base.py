"""Carrier abstraction layer for InsightPilots telephony.

Every adapter implements :class:`TelephonyProviderAdapter`. Adapters never
fabricate call state: when a capability is unsupported they raise
``UnsupportedCapability`` and the capability registry reflects reality so
the UI can hide/disable features.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


class ProviderError(RuntimeError):
    """Carrier-side failure with a bounded, log-safe category."""

    def __init__(self, message: str, *, category: str = "provider_error",
                 provider_code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.category = category
        self.provider_code = provider_code
        self.status_code = status_code


class UnsupportedCapability(ProviderError):
    def __init__(self, capability: str):
        super().__init__(f"Provider does not support {capability}.",
                         category="unsupported_capability")
        self.capability = capability


@dataclass(frozen=True)
class CallLeg:
    """Result of an outbound call initiation attempt."""
    provider_call_id: str
    status: str = "initiated"           # initiated | ringing | failed
    provider_parent_call_id: str | None = None
    sip_call_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedEvent:
    """Provider webhook/callback normalized into a canonical shape."""
    provider: str
    provider_call_id: str
    provider_event_id: str | None
    event: str                           # initiated|ringing|answered|completed|failed|...
    status: str                          # canonical call status
    direction: str | None = None         # inbound | outbound
    from_number: str | None = None
    to_number: str | None = None
    duration_seconds: int | None = None
    answered_seconds: int | None = None
    hangup_cause: str | None = None
    sip_response_code: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    recording_url: str | None = None
    recording_sid: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class TelephonyProviderAdapter(Protocol):
    """Contract every carrier adapter satisfies."""

    provider: str
    display_name: str

    # -- lifecycle ------------------------------------------------------
    def verify_credentials(self) -> dict[str, Any]: ...
    def health_check(self) -> dict[str, Any]: ...

    # -- numbers --------------------------------------------------------
    def list_numbers(self) -> list[dict[str, Any]]: ...
    def search_numbers(self, *, country: str | None = None,
                       area_code: str | None = None,
                       limit: int = 10) -> list[dict[str, Any]]: ...
    def provision_number(self, *, country: str, number_type: str = "local",
                         area_code: str | None = None) -> dict[str, Any]: ...
    def release_number(self, provider_number_id: str) -> dict[str, Any]: ...

    # -- calls ----------------------------------------------------------
    def initiate_call(self, *, to_number: str, from_number: str,
                      metadata: dict[str, Any] | None = None) -> CallLeg: ...
    def hangup_call(self, provider_call_id: str) -> dict[str, Any]: ...
    def get_call_status(self, provider_call_id: str) -> dict[str, Any]: ...

    # -- browser media ----------------------------------------------------
    def browser_credentials(self) -> dict[str, Any]: ...

    # -- webhooks ---------------------------------------------------------
    def verify_webhook(self, *, headers: dict[str, str],
                       body: bytes, url: str) -> bool: ...
    def normalize_event(self, *, body: bytes,
                        content_type: str) -> list[NormalizedEvent]: ...
