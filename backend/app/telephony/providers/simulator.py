"""Deterministic development simulator.

Produces realistic call lifecycles without any carrier or network access.
Explicitly gated: the adapter is only selected when
``telephony_simulator_enabled`` is true AND the environment is not
production (see ``call_engine.resolve_adapter``). It never silently
impersonates a real provider — every artifact is stamped
``simulated: true``.
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from app.telephony.providers.base import (
    CallLeg,
    NormalizedEvent,
    ProviderError,
    UnsupportedCapability,
)


class SimulatorAdapter:
    provider = "simulator"
    display_name = "Development Simulator"

    def __init__(self, org_id: str):
        self.org_id = org_id
        self._numbers = [
            {"provider_number_id": "sim-num-us-1", "e164": "+15550100001",
             "country": "US", "number_type": "local", "capabilities": ["voice"]},
            {"provider_number_id": "sim-num-us-2", "e164": "+15550100002",
             "country": "US", "number_type": "toll_free", "capabilities": ["voice"]},
        ]

    # -- deterministic ids -------------------------------------------------
    @staticmethod
    def _call_id(seed: str) -> str:
        return "simcall_" + hashlib.sha256(seed.encode()).hexdigest()[:20]

    # -- lifecycle ---------------------------------------------------------
    def verify_credentials(self) -> dict[str, Any]:
        return {"ok": True, "detail": "Simulator requires no credentials."}

    def health_check(self) -> dict[str, Any]:
        return {"ok": True, "latency_ms": 0, "detail": "In-process simulator."}

    # -- numbers ------------------------------------------------------------
    def list_numbers(self) -> list[dict[str, Any]]:
        return list(self._numbers)

    def search_numbers(self, *, country: str | None = None,
                       area_code: str | None = None,
                       limit: int = 10) -> list[dict[str, Any]]:
        matches = [n for n in self._numbers
                   if (not country or n["country"] == country.upper())]
        return matches[:limit]

    def provision_number(self, *, country: str, number_type: str = "local",
                         area_code: str | None = None) -> dict[str, Any]:
        num = {
            "provider_number_id": f"sim-num-{int(time.time())}",
            "e164": f"+1{area_code or '555'}010{len(self._numbers):04d}",
            "country": country.upper(), "number_type": number_type,
            "capabilities": ["voice"], "simulated": True,
        }
        self._numbers.append(num)
        return num

    def release_number(self, provider_number_id: str) -> dict[str, Any]:
        self._numbers = [n for n in self._numbers
                         if n["provider_number_id"] != provider_number_id]
        return {"released": provider_number_id, "simulated": True}

    # -- calls ---------------------------------------------------------------
    def initiate_call(self, *, to_number: str, from_number: str,
                      metadata: dict[str, Any] | None = None) -> CallLeg:
        seed = f"{self.org_id}:{to_number}:{from_number}:{time.time_ns()}"
        return CallLeg(
            provider_call_id=self._call_id(seed),
            status="ringing",
            raw={"simulated": True},
        )

    def hangup_call(self, provider_call_id: str) -> dict[str, Any]:
        return {"provider_call_id": provider_call_id, "status": "completed",
                "simulated": True}

    def get_call_status(self, provider_call_id: str) -> dict[str, Any]:
        return {"provider_call_id": provider_call_id, "status": "in_progress",
                "simulated": True}

    # -- browser media ---------------------------------------------------------
    def browser_credentials(self) -> dict[str, Any]:
        return {
            "mode": "simulator",
            "simulated": True,
            "stun_servers": [],
            "identity": f"sim_{self.org_id[:8]}",
        }

    # -- webhooks ---------------------------------------------------------------
    def verify_webhook(self, *, headers: dict[str, str],
                       body: bytes, url: str) -> bool:
        try:
            payload = json.loads(body or b"{}")
        except ValueError:
            return False
        return bool(payload.get("simulator_token")
                    == self._expected_webhook_token(payload))

    def _expected_webhook_token(self, payload: dict) -> str:
        seed = f"{self.org_id}:{payload.get('provider_call_id', '')}"
        return hashlib.sha256(seed.encode()).hexdigest()[:16]

    def normalize_event(self, *, body: bytes,
                        content_type: str) -> list[NormalizedEvent]:
        try:
            payload = json.loads(body or b"{}")
        except ValueError:
            return []
        status_map = {
            "initiated": "initiated", "ringing": "ringing",
            "answered": "in_progress", "completed": "completed",
            "failed": "failed", "busy": "busy", "no_answer": "no_answer",
            "cancelled": "cancelled", "rejected": "rejected",
        }
        status = status_map.get(str(payload.get("event", "")), "failed")
        return [NormalizedEvent(
            provider=self.provider,
            provider_call_id=str(payload.get("provider_call_id", "")),
            provider_event_id=payload.get("event_id"),
            event=str(payload.get("event", "unknown")),
            status=status,
            direction=payload.get("direction"),
            from_number=payload.get("from_number"),
            to_number=payload.get("to_number"),
            duration_seconds=payload.get("duration_seconds"),
            answered_seconds=payload.get("answered_seconds"),
            hangup_cause=payload.get("hangup_cause"),
            error_code=payload.get("error_code"),
            error_message=payload.get("error_message"),
            recording_url=payload.get("recording_url"),
            raw={"simulated": True, "payload": payload},
        )]

    # helper used by tests/dev tooling to fabricate a signed lifecycle event
    @staticmethod
    def make_event(org_id: str, *, provider_call_id: str, event: str,
                   **extra) -> bytes:
        token_seed = f"{org_id}:{provider_call_id}"
        body = {
            "provider_call_id": provider_call_id,
            "event": event,
            "simulator_token": hashlib.sha256(token_seed.encode()).hexdigest()[:16],
            **extra,
        }
        return json.dumps(body).encode()
