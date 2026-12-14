"""Call orchestration engine.

Owns the canonical call lifecycle: policy enforcement → durable CallRecord
→ provider leg → idempotent provider events → terminal projection.

The engine NEVER fabricates carrier state. When no real provider is
configured the only options are (a) the org's legacy log-only dialer, or
(b) the explicitly-gated simulator in non-production environments.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.telephony.models import (
    CallEvent,
    CallRecord,
    TelephonyPhoneNumber,
    TelephonySetting,
)
from app.telephony.numbers import normalize_e164
from app.telephony.policy import (
    ACTIVE_STATUSES,
    PolicyViolation,
    can_transition,
    check_outbound_allowed,
    normalize_legacy_status,
)
from app.telephony.providers import resolve_adapter
from app.telephony.providers.base import (
    NormalizedEvent,
    ProviderError,
    UnsupportedCapability,
)

logger = logging.getLogger(__name__)

ACTIVE = ACTIVE_STATUSES
TERMINAL = {"completed", "busy", "no_answer", "rejected", "cancelled", "failed"}


# ---------------------------------------------------------------- metrics --
def _metrics():
    try:
        from app.observability import metrics as m
        return m
    except Exception:
        return None


def _record_call_metric(kind: str, status: str, duration_s: float | None = None,
                        provider: str | None = None) -> None:
    m = _metrics()
    if m is None:
        return
    attrs = {"provider": provider or "unknown", "status": status}
    try:
        if kind == "started":
            m.telephony_calls_started.add(1, attrs)
        elif kind == "completed":
            m.telephony_calls_completed.add(1, attrs)
            if duration_s is not None:
                m.telephony_call_duration.record(duration_s, attrs)
        elif kind == "failed":
            m.telephony_calls_failed.add(1, attrs)
        elif kind == "answered":
            m.telephony_calls_answered.add(1, attrs)
    except Exception:
        pass


# ------------------------------------------------------------ resolution --
def org_provider(db: Session, org_id: str) -> str:
    row = db.scalar(select(TelephonySetting.provider).where(
        TelephonySetting.organization_id == org_id))
    return row or "mock"


def simulator_allowed() -> bool:
    """Simulator requires explicit enablement and is never allowed in prod."""
    if not getattr(settings, "telephony_simulator_enabled", False):
        return False
    return settings.environment.lower() != "production"


def resolve_org_adapter(db: Session, org_id: str, provider: str | None = None):
    """Resolve adapter honoring the simulator gate. Never silent-fallbacks."""
    provider = provider or org_provider(db, org_id)
    if provider == "simulator" and not simulator_allowed():
        raise PolicyViolation(
            "simulator_disabled",
            "The call simulator is disabled. Configure a real carrier "
            "connection or enable TELEPHONY_SIMULATOR_ENABLED in development.",
            http_status=409)
    if provider == "mock":
        raise PolicyViolation(
            "provider_not_configured",
            "No telephony provider is configured for this workspace. "
            "Connect Twilio, Vonage, Telnyx, Asterisk, or a SIP trunk.",
            http_status=409)
    return resolve_adapter(db, org_id, provider, allow_simulator=simulator_allowed())


# --------------------------------------------------------- outbound call --
def initiate_outbound_call(
    db: Session,
    org_id: str,
    user_id: str,
    *,
    to_number: str,
    from_number: str | None = None,
    lead_id: str | None = None,
    deal_id: str | None = None,
    provider: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> CallRecord:
    """Full server-side outbound flow. Returns the durable CallRecord."""
    try:
        to_e164 = normalize_e164(to_number)
    except ValueError as exc:
        raise PolicyViolation("invalid_destination", str(exc), 422) from exc

    ctx = check_outbound_allowed(db, org_id, to_e164, provider)
    row = ctx.settings_row

    # Caller ID: must be an org-owned active number when the provider is real;
    # legacy setting.phone_number is allowed for BYOC transitional use.
    caller_e164 = from_number
    if caller_e164:
        try:
            caller_e164 = normalize_e164(caller_e164)
        except ValueError as exc:
            raise PolicyViolation("invalid_caller_id", str(exc), 422) from exc
        owned = db.scalar(select(TelephonyPhoneNumber.id).where(
            TelephonyPhoneNumber.organization_id == org_id,
            TelephonyPhoneNumber.e164 == caller_e164,
            TelephonyPhoneNumber.status == "active"))
        if not owned and caller_e164 != row.phone_number:
            raise PolicyViolation(
                "caller_id_not_owned",
                "Caller ID must be a number owned by this workspace.", 403)
    else:
        caller_e164 = row.phone_number

    adapter = resolve_org_adapter(db, org_id, provider or row.provider)

    call = CallRecord(
        organization_id=org_id,
        caller_user_id=user_id,
        lead_id=lead_id,
        deal_id=deal_id,
        direction="outbound",
        from_number=caller_e164,
        to_number=to_e164,
        status="created",
        provider=adapter.provider,
        simulated=(adapter.provider == "simulator"),
    )
    db.add(call)
    db.commit()
    db.refresh(call)

    try:
        transition_call(db, call, "validating")
        transition_call(db, call, "authorized")
        transition_call(db, call, "connecting")

        meta = dict(metadata or {})
        meta.setdefault("status_callback_url", _status_callback_url(adapter.provider))
        if adapter.provider == "asterisk":
            # Click-to-call: originate rings the agent's WebRTC endpoint into
            # the policy-checked click2call dialplan context.
            from app.telephony.models import TelephonyExtension
            ext = db.scalar(select(TelephonyExtension).where(
                TelephonyExtension.organization_id == org_id,
                TelephonyExtension.user_id == user_id,
                TelephonyExtension.is_active == True))  # noqa: E712
            if ext is None:
                raise PolicyViolation(
                    "no_sip_endpoint",
                    "No active SIP extension for this user. Provision one via "
                    "POST /telephony/extensions first.", 409)
            meta.setdefault("endpoint", f"PJSIP/{ext.extension}")
            meta.setdefault("context", "click2call")
            meta.setdefault("extension", "outbound")
            meta.setdefault("app", "insightpilots")
        leg = adapter.initiate_call(
            to_number=to_e164, from_number=caller_e164, metadata=meta)

        call.provider_call_id = leg.provider_call_id
        if leg.sip_call_id:
            call.sip_call_id = leg.sip_call_id
        transition_call(db, call, "ringing" if leg.status in
                        ("ringing", "initiated", "down", "started", "new")
                        else leg.status)
        _record_call_metric("started", call.status, provider=adapter.provider)
    except (ProviderError, UnsupportedCapability) as exc:
        transition_call(db, call, "failed")
        call.error_category = getattr(exc, "category", "provider_error")
        call.hangup_cause = str(exc)[:200]
        db.commit()
        _record_call_metric("failed", "failed", provider=adapter.provider)
        raise
    except Exception as exc:  # adapter blew up unexpectedly
        transition_call(db, call, "failed")
        call.error_category = "internal_error"
        call.hangup_cause = str(exc)[:200]
        db.commit()
        _record_call_metric("failed", "failed", provider=adapter.provider)
        raise ProviderError(f"Call setup failed: {exc}",
                            category="internal_error") from exc

    db.commit()
    db.refresh(call)
    return call


def _status_callback_url(provider: str) -> str | None:
    base = (getattr(settings, "telephony_webhook_base_url", "") or "").rstrip("/")
    if not base:
        return None
    return f"{base}/telephony/webhooks/{provider}"


# ------------------------------------------------------------- lifecycle --
def transition_call(db: Session, call: CallRecord, target: str,
                    *, provider: str | None = None,
                    provider_event_id: str | None = None,
                    payload: dict | None = None) -> CallRecord:
    """Validated state transition. Terminal states are sticky."""
    current = normalize_legacy_status(call.status)
    target = normalize_legacy_status(target)
    if current == target:
        return call
    if current in TERMINAL:
        logger.warning("Ignoring transition %s→%s on terminal call %s",
                       current, target, call.id)
        return call
    if not can_transition(current, target):
        logger.warning("Illegal call transition %s→%s for call %s",
                       current, target, call.id)
        # Allow provider-authoritative jumps to terminal states.
        if target not in TERMINAL:
            return call

    call.status = target
    now = datetime.now(timezone.utc)
    if target == "in_progress" and call.answered_at is None:
        call.answered_at = now
    if target in TERMINAL:
        call.ended_at = call.ended_at or now
        if call.answered_at and call.billable_seconds is None:
            answered = call.answered_at
            if answered.tzinfo is None:
                answered = answered.replace(tzinfo=timezone.utc)
            ended = call.ended_at
            if ended.tzinfo is None:
                ended = ended.replace(tzinfo=timezone.utc)
            call.billable_seconds = max(0, int((ended - answered).total_seconds()))
        elif call.billable_seconds is None:
            call.billable_seconds = 0
        _record_call_metric("completed", target,
                            (call.billable_seconds or 0) / 60.0
                            if call.billable_seconds else None,
                            provider=call.provider)
        if target == "failed":
            _record_call_metric("failed", target, provider=call.provider)
    elif target == "in_progress":
        _record_call_metric("answered", target, provider=call.provider)

    db.add(CallEvent(
        organization_id=call.organization_id,
        call_id=call.id,
        provider=provider or call.provider or "local",
        provider_event_id=provider_event_id,
        event=f"transition:{target}",
        status=target,
        payload=payload or {},
        processed_at=now,
    ))
    return call


# -------------------------------------------------------------- events ----
def apply_provider_event(db: Session, *, provider: str,
                         adapter, event: NormalizedEvent) -> dict[str, Any]:
    """Idempotently apply one normalized carrier event.

    Dedupes on (provider, provider_event_id); out-of-order events are
    tolerated — terminal states are sticky and illegal forward jumps are
    dropped with a warning.
    """
    # Dedupe
    if event.provider_event_id:
        existing = db.scalar(select(CallEvent.id).where(
            CallEvent.provider == provider,
            CallEvent.provider_event_id == event.provider_event_id))
        if existing:
            return {"duplicate": True, "provider_event_id": event.provider_event_id}

    call = None
    if event.provider_call_id:
        call = db.scalar(select(CallRecord).where(
            CallRecord.provider_call_id == event.provider_call_id,
            CallRecord.organization_id.isnot(None)))
        # Inbound calls may not exist yet — create below.
    if call is None and event.direction == "inbound":
        call = _create_inbound_call(db, provider, event)
    if call is None:
        # Record the orphan event for reconciliation.
        db.add(CallEvent(
            organization_id=_org_for_event(db, event),
            call_id=None,
            provider=provider,
            provider_call_id=event.provider_call_id,
            provider_event_id=event.provider_event_id,
            event=event.event,
            status=event.status,
            payload=_safe_raw(event),
            processed_at=datetime.now(timezone.utc),
        ))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return {"duplicate": True}
        return {"orphan": True, "provider_call_id": event.provider_call_id}

    org_id = call.organization_id
    transition_call(db, call, event.status, provider=provider,
                    provider_event_id=event.provider_event_id,
                    payload=_safe_raw(event))

    # Enrich the call record from the event.
    if event.duration_seconds is not None:
        call.duration_seconds = max(call.duration_seconds or 0,
                                    event.duration_seconds)
    if event.answered_seconds is not None and call.answered_at is None \
            and event.status == "in_progress":
        call.billable_seconds = event.answered_seconds
    if event.hangup_cause:
        call.hangup_cause = str(event.hangup_cause)[:200]
    if event.sip_response_code is not None:
        call.sip_response_code = event.sip_response_code
    if event.error_code or event.error_message:
        call.error_category = (event.error_code or "provider_error")[:64]
    if event.recording_url and not call.recording_url:
        call.recording_url = event.recording_url[:500]

    db.commit()

    # Post-call workflow: CRM activity + domain event (idempotent via
    # provider_event_id so webhook retries don't duplicate).
    if event.status in TERMINAL:
        try:
            _post_call_side_effects(db, call, event)
        except Exception:
            logger.exception("Post-call side effects failed for %s", call.id)

    return {"call_id": call.id, "status": call.status,
            "organization_id": org_id}


def _post_call_side_effects(db: Session, call: CallRecord,
                             event: NormalizedEvent) -> None:
    from app.crm.models import Activity
    from app.events.schemas import EventIngest
    from app.events.service import record_event

    direction = call.direction or event.direction or "outbound"
    missed = event.status in ("no_answer", "busy", "failed", "rejected") \
        and direction == "inbound"
    activity_type = "call"
    subject = (f"Missed inbound call from {call.from_number}"
               if missed else
               f"{direction.capitalize()} call {call.status.replace('_', ' ')}")
    db.add(Activity(
        organization_id=call.organization_id,
        lead_id=call.lead_id,
        owner_id=call.caller_user_id,
        activity_type=activity_type,
        subject=subject[:300],
        body=(f"Duration: {call.duration_seconds or 0}s. "
              f"Provider: {call.provider or 'unknown'}. "
              f"Hangup: {call.hangup_cause or 'n/a'}."
              + (" SIMULATED." if call.simulated else ""))[:4000],
        activity_metadata={
            "call_id": call.id, "channel": "voice",
            "direction": direction, "status": event.status,
            "disposition_code": call.disposition_code,
            "provider": call.provider, "simulated": call.simulated,
            "has_recording": bool(call.recording_url),
            "has_transcript": bool(call.transcript),
        },
        occurred_at=call.ended_at or datetime.now(timezone.utc),
    ))
    record_event(db, call.organization_id, EventIngest(
        event_name="call.missed" if missed else "call.completed",
        actor_id=call.from_number, actor_type="contact",
        lead_id=call.lead_id,
        source=f"telephony:{call.provider or 'unknown'}",
        properties={
            "call_id": call.id, "direction": direction,
            "status": event.status, "duration_seconds": call.duration_seconds,
            "provider": call.provider, "simulated": call.simulated,
        },
        idempotency_key=(f"call:{call.provider_call_id or call.id}:"
                         f"{event.provider_event_id or event.status}"),
    ))
    db.commit()

    # Recording/transcription pipeline (async; never blocks call state).
    if call.recording_status == "none" and (
            call.provider == "asterisk" or call.recording_url):
        try:
            from app.telephony.recording_pipeline import queue_recording_pipeline
            queue_recording_pipeline.delay(call.id)
        except Exception:
            logger.warning("Could not enqueue recording pipeline for %s",
                           call.id, exc_info=True)


def _create_inbound_call(db: Session, provider: str,
                         event: NormalizedEvent) -> CallRecord | None:
    """Resolve tenant from the dialed number's owner record."""
    to = event.to_number
    if not to:
        return None
    try:
        to_e164 = normalize_e164(to)
    except ValueError:
        return None
    number = db.scalar(select(TelephonyPhoneNumber).where(
        TelephonyPhoneNumber.e164 == to_e164,
        TelephonyPhoneNumber.status == "active"))
    if not number:
        return None
    # Resolve the caller's communication identity — links the call to the
    # right customer even when the dialed number is shared/team-owned.
    lead_id = None
    try:
        from app.customer import service as customer_service
        ident = customer_service.resolve_identity(
            db, number.organization_id, "voice",
            event.from_number or "", source="inbound_call")
        db.flush()
        lead_id = ident.lead_id
    except Exception:
        logger.exception("Voice identity resolution failed")

    call = CallRecord(
        organization_id=number.organization_id,
        lead_id=lead_id,
        direction="inbound",
        from_number=(event.from_number or "unknown")[:32],
        to_number=to_e164,
        status="created",
        provider=provider,
        provider_call_id=event.provider_call_id,
        simulated=(provider == "simulator"),
    )
    db.add(call)
    db.flush()
    transition_call(db, call, event.status or "ringing",
                    provider=provider,
                    provider_event_id=event.provider_event_id,
                    payload=_safe_raw(event))
    return call


def _org_for_event(db: Session, event: NormalizedEvent) -> str | None:
    """Best-effort org resolution for orphan events (empty org tolerated
    only for truly unresolvable traffic — logged for reconciliation)."""
    if event.provider_call_id:
        call = db.scalar(select(CallRecord.organization_id).where(
            CallRecord.provider_call_id == event.provider_call_id))
        if call:
            return call
    return None


def _safe_raw(event: NormalizedEvent) -> dict:
    raw = dict(event.raw or {})
    # Redact obvious secrets if a provider echoes them back.
    for key in ("auth_token", "api_key", "api_secret", "password",
                "access_token", "refresh_token", "signature"):
        raw.pop(key, None)
    return raw


# ----------------------------------------------------------- call control --
def hangup_call(db: Session, org_id: str, call_id: str) -> CallRecord:
    call = _get_call(db, org_id, call_id)
    if call.status in TERMINAL:
        return call
    adapter = resolve_org_adapter(db, org_id, call.provider)
    if call.provider_call_id:
        try:
            adapter.hangup_call(call.provider_call_id)
        except UnsupportedCapability:
            pass  # local hangup still applies
        except ProviderError as exc:
            logger.warning("Provider hangup failed for %s: %s", call.id, exc)
    transition_call(db, call, "completed", provider="local")
    db.commit()
    return call


def hold_call(db: Session, org_id: str, call_id: str, *, on_hold: bool) -> CallRecord:
    call = _get_call(db, org_id, call_id)
    if call.provider == "asterisk" and call.provider_call_id:
        try:
            adapter = resolve_org_adapter(db, org_id, call.provider)
            adapter.set_hold(call.provider_call_id, on_hold=on_hold)  # type: ignore[attr-defined]
        except Exception as exc:
            raise PolicyViolation("hold_failed",
                                  f"Engine hold failed: {exc}", 502) from exc
    target = "on_hold" if on_hold else "in_progress"
    transition_call(db, call, target, provider="local")
    db.commit()
    return call


def transfer_call(db: Session, org_id: str, call_id: str, *,
                  target: str) -> CallRecord:
    """Transfer via provider where supported; otherwise record intent and
    let the agent complete the transfer on their device."""
    call = _get_call(db, org_id, call_id)
    adapter = resolve_org_adapter(db, org_id, call.provider)
    caps = _caps(adapter.provider)
    if not caps.get("transfer"):
        raise PolicyViolation("transfer_unsupported",
                              f"{adapter.display_name} does not support "
                              "server-side transfer for this call.", 422)
    transition_call(db, call, "transferring", provider="local")
    try:
        # Provider-specific transfer payload; adapters expose it through
        # initiate-style metadata. Telnyx/Twilio implement via actions.
        adapter.transfer_call(call.provider_call_id, target)  # type: ignore[attr-defined]
    except (AttributeError, UnsupportedCapability) as exc:
        raise PolicyViolation("transfer_failed", str(exc), 502) from exc
    transition_call(db, call, "completed", provider="local")
    db.commit()
    return call


def _caps(provider: str) -> dict:
    from app.telephony.providers import CAPABILITIES
    return CAPABILITIES.get(provider, {})


# ------------------------------------------------------------- webhooks ---
def resolve_webhook_adapter(db: Session, provider: str, body: bytes):
    """Resolve the adapter (+ org) that should verify/normalize an inbound
    provider webhook. Tenant is derived from trusted provider payload
    fields (AccountSid, dialed number) — never from caller-supplied org ids
    except the dev-only simulator."""
    import json
    from app.telephony.providers.simulator import SimulatorAdapter
    from app.telephony.providers.twilio import TwilioVoiceAdapter
    from app.telephony.providers.vonage import VonageVoiceAdapter
    from app.telephony.providers.telnyx import TelnyxAdapter
    from app.telephony.providers.asterisk import AsteriskAdapter
    from app.telephony.providers import _tenant_credentials

    if provider == "simulator":
        try:
            payload = json.loads(body or b"{}")
        except ValueError:
            payload = {}
        org_id = str(payload.get("organization_id") or "")
        if not org_id or not simulator_allowed():
            return None, None
        return SimulatorAdapter(org_id), org_id

    if provider == "asterisk":
        from app.config import settings as _s
        cfg = {"ari_url": _s.asterisk_ari_url, "ari_username": _s.asterisk_ari_username,
               "ari_password": _s.asterisk_ari_password, "ws_url": _s.asterisk_ws_url,
               "webhook_secret": _s.asterisk_webhook_secret}
        return AsteriskAdapter(cfg), None

    if provider == "twilio":
        # Identify tenant by AccountSid in the form payload.
        try:
            from urllib.parse import parse_qs
            params = parse_qs(body.decode())
            account_sid = (params.get("AccountSid") or [""])[0]
        except Exception:
            account_sid = ""
        org_id = _find_org_by_credential(db, "twilio", "account_sid", account_sid) \
            if account_sid else None
        creds = _tenant_credentials(db, org_id, "twilio") if org_id else {}
        if not creds.get("auth_token"):
            creds["auth_token"] = getattr(settings, "twilio_auth_token", "")
            creds["account_sid"] = getattr(settings, "twilio_account_sid", "")
        return TwilioVoiceAdapter(db, org_id or "", creds), org_id

    if provider in ("vonage", "telnyx"):
        # Resolve org via the dialed number when possible.
        org_id = _org_by_dialed_number(db, body)
        creds = _tenant_credentials(db, org_id, provider) if org_id else {}
        if provider == "vonage":
            if not creds.get("private_key"):
                creds.update({
                    "application_id": settings.vonage_application_id,
                    "api_key": settings.vonage_api_key,
                    "api_secret": settings.vonage_api_secret,
                    "private_key": settings.vonage_private_key,
                    "webhook_public_key": settings.vonage_webhook_public_key,
                })
            return VonageVoiceAdapter(creds), org_id
        creds.setdefault("api_key", settings.telnyx_api_key)
        creds.setdefault("webhook_public_key", settings.telnyx_webhook_public_key)
        return TelnyxAdapter(creds), org_id

    return None, None


def _find_org_by_credential(db: Session, provider: str, key: str,
                            value: str) -> str | None:
    if not value:
        return None
    from app.studio.models import TenantIntegrationCredential
    from app.auth.security import decrypt_token
    rows = db.scalars(select(TenantIntegrationCredential).where(
        TenantIntegrationCredential.provider == provider,
        TenantIntegrationCredential.is_active == True))  # noqa: E712
    for row in rows:
        try:
            import json as _json
            data = _json.loads(decrypt_token(row.credentials_encrypted) or "{}")
            if str(data.get(key) or "") == value:
                return row.organization_id
        except Exception:
            continue
    return None


def _org_by_dialed_number(db: Session, body: bytes) -> str | None:
    try:
        payload = json.loads(body or b"{}")
    except ValueError:
        payload = {}
    candidates = []
    # Vonage shape: {"to": "tel:+1..."}; Telnyx: data.payload.to
    to = payload.get("to")
    if isinstance(to, str):
        candidates.append(to.replace("tel:", ""))
    inner = (payload.get("data") or {}).get("payload") or {}
    if isinstance(inner.get("to"), str):
        candidates.append(inner["to"])
    for raw in candidates:
        try:
            e164 = normalize_e164(raw)
        except ValueError:
            continue
        num = db.scalar(select(TelephonyPhoneNumber.organization_id).where(
            TelephonyPhoneNumber.e164 == e164,
            TelephonyPhoneNumber.status == "active"))
        if num:
            return num
    return None


def _get_call(db: Session, org_id: str, call_id: str) -> CallRecord:
    from fastapi import HTTPException
    call = db.scalar(select(CallRecord).where(
        CallRecord.id == call_id, CallRecord.organization_id == org_id))
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")
    return call


# --------------------------------------------------------- browser media --
def browser_credentials(db: Session, org_id: str, user_id: str) -> dict:
    adapter = resolve_org_adapter(db, org_id)
    creds = adapter.browser_credentials()
    creds["provider"] = adapter.provider
    creds["display_name"] = adapter.display_name
    creds["simulated"] = adapter.provider == "simulator"
    creds["capabilities"] = _caps(adapter.provider)
    if adapter.provider == "asterisk":
        # Attach the user's provisioned SIP endpoint credentials.
        from app.telephony.models import TelephonyExtension
        from app.auth.security import decrypt_token
        ext = db.scalar(select(TelephonyExtension).where(
            TelephonyExtension.organization_id == org_id,
            TelephonyExtension.user_id == user_id,
            TelephonyExtension.is_active == True))  # noqa: E712
        if ext is None or ext.sync_status != "active":
            raise PolicyViolation(
                "no_sip_endpoint",
                "No active SIP extension for this user. Provision one via "
                "POST /telephony/extensions first.", 409)
        creds.update({
            "mode": "sipjs",
            "sip_uri": f"sip:{ext.extension}@{creds.get('ws_url', '').split('/')[2] if creds.get('ws_url') else 'asterisk'}",
            "sip_username": ext.sip_username,
            "sip_password": decrypt_token(ext.password_encrypted),
            "extension": ext.extension,
            "display_name": ext.display_name or ext.extension,
        })
    return creds
