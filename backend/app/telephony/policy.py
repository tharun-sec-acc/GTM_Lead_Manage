"""Outbound calling policy enforcement.

Every check runs server-side before a call leg is created — browser input
can never bypass these. Denials raise ``PolicyViolation`` which the engine
maps to a 403/422 with a bounded reason code.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.telephony.models import CallBlocklist, CallRecord, TelephonySetting
from app.telephony.numbers import destination_prefix, inspect_number

ACTIVE_STATUSES = ("created", "validating", "authorized", "connecting",
                   "ringing", "in_progress", "on_hold", "transferring")
TERMINAL_STATUSES = ("completed", "busy", "no_answer", "rejected",
                     "cancelled", "failed")

# Canonical call state machine. Terminal states have no outgoing edges.
TRANSITIONS: dict[str, set[str]] = {
    "created": {"validating", "failed", "cancelled"},
    "validating": {"authorized", "failed", "cancelled"},
    "authorized": {"connecting", "failed", "cancelled"},
    "connecting": {"ringing", "answered", "in_progress", "busy",
                   "no_answer", "failed", "cancelled", "rejected"},
    "ringing": {"in_progress", "answered", "busy", "no_answer", "failed",
                "cancelled", "rejected"},
    "answered": {"in_progress", "completed", "failed"},
    "in_progress": {"on_hold", "transferring", "completed", "failed"},
    "on_hold": {"in_progress", "transferring", "completed", "failed"},
    "transferring": {"in_progress", "completed", "failed"},
    "completed": set(), "busy": set(), "no_answer": set(),
    "rejected": set(), "cancelled": set(), "failed": set(),
    # legacy statuses kept for backward compatibility with old CallRecords
    "initiated": {"ringing", "in_progress", "completed", "busy",
                  "no_answer", "failed", "cancelled"},
    "logging": {"completed"},
    "demo": set(),
}


class PolicyViolation(Exception):
    def __init__(self, code: str, message: str, http_status: int = 403):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


@dataclass
class PolicyContext:
    settings_row: TelephonySetting
    policy: dict[str, Any]


def get_policy_context(db: Session, org_id: str) -> PolicyContext:
    row = db.scalar(select(TelephonySetting).where(
        TelephonySetting.organization_id == org_id))
    if not row:
        raise PolicyViolation("telephony_not_configured",
                              "Telephony is not configured for this workspace.",
                              http_status=409)
    return PolicyContext(settings_row=row, policy=row.policy_json or {})


def check_outbound_allowed(db: Session, org_id: str, to_e164: str,
                           provider: str | None = None) -> PolicyContext:
    """Run the full pre-dial policy chain. Returns context on success."""
    if not getattr(settings, "telephony_enabled", True):
        raise PolicyViolation("telephony_disabled",
                              "Telephony is disabled platform-wide.", 503)

    ctx = get_policy_context(db, org_id)
    row, policy = ctx.settings_row, ctx.policy

    if not row.is_active:
        raise PolicyViolation("telephony_inactive",
                              "Telephony is deactivated for this workspace.", 409)

    # Number sanity: must be a possible + valid-ish number; premium-rate
    # destinations are blocked by default (toll-fraud prevention).
    info = inspect_number(to_e164)
    if not info.is_valid:
        raise PolicyViolation("invalid_destination",
                              f"{to_e164} is not a valid telephone number.", 422)
    if info.number_type == "premium_rate" and not policy.get("allow_premium_rate"):
        raise PolicyViolation("premium_rate_blocked",
                              "Premium-rate destinations are not permitted.", 403)

    # Destination prefix allowlist (empty = all non-premium destinations).
    allowed = policy.get("allowed_destination_prefixes") or []
    if allowed:
        prefix = destination_prefix(to_e164)
        if prefix not in allowed:
            raise PolicyViolation("destination_not_allowed",
                                  f"Calls to {prefix} are not permitted by policy.", 403)

    # Org blocklist (DNC / suppression).
    blocked = db.scalar(select(CallBlocklist.id).where(
        CallBlocklist.organization_id == org_id,
        CallBlocklist.phone_e164 == to_e164))
    if blocked:
        raise PolicyViolation("number_blocked",
                              "This number is on the workspace calling blocklist.", 403)

    # Calling window (UTC hours; optional per-org policy).
    window = policy.get("calling_window_utc") or {}
    if window.get("enabled"):
        now = datetime.now(timezone.utc)
        start = int(window.get("start_hour", 0))
        end = int(window.get("end_hour", 24))
        days = window.get("days")  # e.g. [0,1,2,3,4] Mon-Fri
        if days is not None and now.weekday() not in days:
            raise PolicyViolation("outside_calling_hours",
                                  "Outside the configured calling window.", 403)
        hour = now.hour + now.minute / 60
        in_window = start <= hour < end if start < end else (hour >= start or hour < end)
        if not in_window:
            raise PolicyViolation("outside_calling_hours",
                                  "Outside the configured calling window.", 403)

    # Concurrency limit.
    max_concurrent = int(policy.get("max_concurrent_calls")
                         or getattr(settings, "telephony_default_concurrency", 5))
    active = db.scalar(select(func.count(CallRecord.id)).where(
        CallRecord.organization_id == org_id,
        CallRecord.status.in_(ACTIVE_STATUSES))) or 0
    if active >= max_concurrent:
        raise PolicyViolation("concurrency_limit",
                              f"Concurrent call limit reached ({max_concurrent}).", 429)

    return ctx


def check_managed_billing_allowed(db: Session, org_id: str,
                                  estimated_cost_cents: int = 0) -> None:
    """Managed-calling gate: hard-disabled until commercial activation."""
    if not getattr(settings, "telephony_managed_calling_enabled", False):
        raise PolicyViolation("managed_calling_disabled",
                              "Managed calling credits are not yet activated.", 403)
    # TODO(managed): balance check + reservation against wallet ledger.


def is_terminal(status: str) -> bool:
    return status in TERMINAL_STATUSES


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, set()) or current == target


def normalize_legacy_status(status: str) -> str:
    """Map legacy CallRecord statuses onto the canonical machine."""
    return {
        "initiated": "connecting",
        "logging": "completed",
        "demo": "completed",
    }.get(status, status)
