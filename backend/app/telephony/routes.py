from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_current_user, get_tenant_context, require_role
from app.auth.models import User
from app.auth.security import encrypt_token
from app.database import get_db
from app.telephony import call_engine
from app.telephony.numbers import inspect_number, normalize_e164
from app.telephony.policy import PolicyViolation
from app.telephony.providers import CAPABILITIES, list_providers, resolve_adapter
from app.telephony.providers.base import ProviderError, UnsupportedCapability
from app.telephony.models import (
    CallBlocklist,
    TelephonyPhoneNumber,
    TelephonySipTrunk,
)
from app.telephony.schemas import (
    CallBlockRequest,
    CallDialRequest,
    CallHoldRequest,
    CallInitiate,
    CallNoteRequest,
    CallTransferRequest,
    PhoneNumberAssign,
    PhoneNumberCreate,
    SipTrunkCreate,
    CallUpdate,
    CallResponse,
    TelephonySettingUpdate,
    TelephonySettingResponse,
    WebCallCreateRequest,
    WebCallLinkResponse,
    WebCallSessionInfo,
    BatchAgentCampaignRequest,
    BatchAgentCampaignResponse,
)
from app.telephony import service

router = APIRouter(prefix="/telephony", tags=["Voice Calling & Telephony"])


@router.get("/calls", response_model=list[CallResponse])
def get_calls(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.list_calls(db, tenant.organization_id)


@router.post("/calls/dial", response_model=CallResponse, status_code=status.HTTP_201_CREATED)
def dial_call(
    data: CallInitiate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    try:
        return service.initiate_call(db, tenant.organization_id, tenant.user_id, data)
    except PolicyViolation as exc:
        _policy_error(exc)


@router.post("/calls/{call_id}/hangup", response_model=CallResponse)
def hangup_call(
    call_id: str,
    data: CallUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.end_call(db, tenant.organization_id, call_id, data)


@router.get("/settings", response_model=TelephonySettingResponse)
def get_telephony_settings(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.get_settings(db, tenant.organization_id)


@router.post("/settings", response_model=TelephonySettingResponse)
def update_telephony_settings(
    data: TelephonySettingUpdate,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    return service.update_settings(db, tenant.organization_id, data)


# --- WebRTC Client Audio Token ---
@router.post("/token")
def get_softphone_token(
    tenant: TenantContext = Depends(get_tenant_context),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generates authorized WebRTC device capability token for in-browser calling."""
    return service.get_telephony_token(db, tenant.organization_id, user.id)


# --- Inbound Telephony Webhook ---
@router.post("/webhooks/incoming", response_model=CallResponse, status_code=status.HTTP_201_CREATED)
def handle_incoming_carrier_call(
    from_number: str,
    to_number: str,
    org_id: str,
    db: Session = Depends(get_db),
):
    """Processes incoming carrier calls, matching caller-ID to CRM leads and activating the softphone."""
    return service.handle_incoming_call(db, org_id, from_number, to_number)


# --- Sarvam AI Indic Voice Agent Routes ---
from app.telephony.sarvam_service import (
    SarvamVoiceAgentService,
    SUPPORTED_INDIC_LANGUAGES,
    AGENT_PERSONAS,
    INDIC_DISPOSITIONS,
)
from app.telephony.schemas import (
    SarvamOutboundCallRequest,
    SarvamTurnRequest,
    SarvamCompleteCallRequest,
)
from app.tenant_integrations.service import get_tenant_credential


@router.get("/sarvam/languages")
def get_sarvam_languages():
    """Lists supported Indian languages, personas, and dispositions for autonomous voice agents."""
    return {
        "provider": "sarvam_ai",
        "reference": "https://www.sarvam.ai/products/voice-agents",
        "languages": SUPPORTED_INDIC_LANGUAGES,
        "personas": AGENT_PERSONAS,
        "sample_dispositions": INDIC_DISPOSITIONS,
        "dispositions": INDIC_DISPOSITIONS,
    }


@router.get("/sarvam/lead-context/{lead_id}")
def get_sarvam_lead_context(
    lead_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Resolves complete Lead 360 context to auto-configure Sarvam Voice Agent calling."""
    creds = get_tenant_credential(db, tenant.organization_id, "sarvam_ai")
    sarvam_svc = SarvamVoiceAgentService(api_key=creds.get("api_key"))
    return sarvam_svc.resolve_lead_context(db, tenant.organization_id, lead_id)


@router.post("/sarvam/calls/{call_id}/complete")
def complete_sarvam_agent_call(
    call_id: str,
    data: SarvamCompleteCallRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Finalizes Sarvam voice call, analyzes sentiment, and auto-syncs across Central OS."""
    creds = get_tenant_credential(db, tenant.organization_id, "sarvam_ai")
    sarvam_svc = SarvamVoiceAgentService(api_key=creds.get("api_key"))

    return sarvam_svc.complete_agent_call(
        db=db,
        org_id=tenant.organization_id,
        user_id=tenant.user_id,
        call_id=call_id,
        lead_id=data.lead_id,
        disposition_code=data.disposition_code,
        duration_seconds=data.duration_seconds,
        transcript_turns=data.transcript_turns,
        auto_send_whatsapp=data.auto_send_whatsapp,
        auto_schedule_crm=data.auto_schedule_crm,
    )


@router.post("/sarvam/outbound-agent")
def launch_sarvam_voice_agent_call(
    data: SarvamOutboundCallRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Dispatches an autonomous AI voice agent call using Sarvam AI Indic models."""
    creds = get_tenant_credential(db, tenant.organization_id, "sarvam_ai")
    sarvam_svc = SarvamVoiceAgentService(api_key=creds.get("api_key"))

    call_session = sarvam_svc.initiate_voice_agent_call(
        to_number=data.to_number,
        lead_name=data.lead_name,
        company_name=data.company_name,
        language=data.language,
        agent_persona=data.agent_persona,
        call_objective=data.objective,
    )

    # Persist in CallRecord table
    call_record = service.initiate_call(
        db,
        tenant.organization_id,
        tenant.user_id,
        CallInitiate(to_number=data.to_number, lead_id=data.lead_id),
    )
    call_record.notes = f"Autonomous Sarvam AI Voice Agent ({call_session['language_name']}) dispatched."
    db.commit()

    call_session["call_record_id"] = call_record.id
    return call_session


@router.post("/sarvam/simulate-turn")
def simulate_sarvam_turn(
    data: SarvamTurnRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Processes simulated speech audio from the browser softphone and returns Indic speech synthesis."""
    creds = get_tenant_credential(db, tenant.organization_id, "sarvam_ai")
    sarvam_svc = SarvamVoiceAgentService(api_key=creds.get("api_key"))

    return sarvam_svc.simulate_agent_turn(
        user_utterance=data.user_speech_transcript,
        lead_name=data.lead_name,
        company_name=data.company_name,
        language=data.language,
    )


# --- WebCalling (In-Browser WebRTC Click-to-Call) ---
@router.post("/webcall/create-link", response_model=WebCallLinkResponse, status_code=status.HTTP_201_CREATED)
def create_webcall_link(
    data: WebCallCreateRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Generates an in-browser WebRTC Click-to-Call link for prospects and buyers."""
    return service.create_webcall_link(db, tenant.organization_id, tenant.user_id, data)


@router.get("/webcall/{call_id}/session", response_model=WebCallSessionInfo)
def get_webcall_session_info(
    call_id: str,
    db: Session = Depends(get_db),
):
    """Public WebCalling session resolver used by browser audio clients."""
    return service.get_webcall_session(db, call_id)


@router.post("/webcall/{call_id}/connect")
def connect_webcall_session(
    call_id: str,
    db: Session = Depends(get_db),
):
    """Connects WebRTC audio channel when buyer starts call."""
    return service.connect_webcall(db, call_id)


# --- Autonomous Voice Agent Batch Campaign ---
@router.post("/agent/batch-campaign", response_model=BatchAgentCampaignResponse)
def dispatch_batch_agent_campaign(
    data: BatchAgentCampaignRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Launches autonomous Indic voice calls to a batch of CRM leads."""
    return service.launch_batch_agent_campaign(db, tenant.organization_id, tenant.user_id, data)


@router.get("/rates")
def get_telephony_cost_rates(
    tenant: TenantContext = Depends(get_tenant_context),
):
    """Strictly separates free browser-to-browser WebRTC calling from billable PSTN carrier rates."""
    return {
        "webrtc_browser": {
            "mode": "browser_to_browser_webrtc",
            "cost_per_minute_inr": 0.0,
            "requires_pstn_carrier": False,
            "note": "Free WebRTC browser-to-browser audio only. Does NOT dial external phone numbers.",
        },
        "pstn_carrier_rates": [
            {"country": "India", "prefix": "+91", "carrier": "exotel", "rate_per_min_inr": 0.65},
            {"country": "United States / Canada", "prefix": "+1", "carrier": "twilio", "rate_per_min_inr": 1.40},
            {"country": "United Kingdom", "prefix": "+44", "carrier": "twilio", "rate_per_min_inr": 2.10},
            {"country": "UAE", "prefix": "+971", "carrier": "twilio", "rate_per_min_inr": 4.80},
            {"country": "Singapore", "prefix": "+65", "carrier": "plivo", "rate_per_min_inr": 2.30},
        ],
    }


@router.get("/contact-centre/status")
def get_contact_centre_status(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Contact centre queue health: business hours, missed-call recovery queue, and quality score."""
    from datetime import datetime, timezone

    calls = service.list_calls(db, tenant.organization_id)
    missed = [
        {"call_id": c.id, "to_number": c.to_number, "status": c.status, "created_at": c.created_at.isoformat()}
        for c in calls
        if c.status in ("no_answer", "failed", "busy") or (c.status == "completed" and c.duration_seconds == 0)
    ][:20]
    completed = [c for c in calls if c.status == "completed" and c.duration_seconds > 0]
    positive = sum(1 for c in completed if (c.sentiment or "").lower() == "positive")
    quality_score = round((positive / len(completed)) * 100.0, 1) if completed else 0.0
    now_utc = datetime.now(timezone.utc)
    # IST = UTC + 5:30 -> check 09:00-19:00 IST business hours
    ist_hour = (now_utc.hour + 5 + (1 if now_utc.minute >= 30 else 0)) % 24
    return {
        "business_hours_ist": "09:00 - 19:00 IST",
        "within_business_hours": 9 <= ist_hour < 19,
        "total_calls": len(calls),
        "missed_call_recovery_queue": missed,
        "missed_count": len(missed),
        "positive_quality_pct": quality_score,
    }


@router.post("/calls/{call_id}/disposition")
def record_call_disposition(
    call_id: str,
    payload: dict,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Records call disposition & notes and syncs an Activity onto the linked CRM Lead."""
    from sqlalchemy import select
    from app.crm.models import Activity
    from app.telephony.models import CallRecord

    call = db.scalar(
        select(CallRecord).where(CallRecord.id == call_id, CallRecord.organization_id == tenant.organization_id)
    )
    if not call:
        raise HTTPException(status_code=404, detail="Call log not found.")
    disposition = str(payload.get("disposition") or "connected").strip()
    notes = str(payload.get("notes") or "").strip()
    call.disposition_code = disposition
    call.notes = notes
    call.ai_summary = f"[{disposition}] {notes}".strip()
    if call.lead_id:
        db.add(
            Activity(
                organization_id=tenant.organization_id,
                lead_id=call.lead_id,
                owner_id=tenant.user_id,
                activity_type="call",
                subject=f"Call disposition: {disposition}",
                body=notes or f"Call {call.id} marked {disposition}.",
            )
        )
    db.commit()
    return {"call_id": call.id, "disposition": disposition, "crm_activity_logged": bool(call.lead_id)}




# ==========================================================================
# Carrier engine: providers, numbers, trunks, call control, webhooks
# ==========================================================================

def _policy_error(exc: PolicyViolation):
    raise HTTPException(status_code=exc.http_status,
                        detail={"code": exc.code, "message": str(exc)})


def _provider_error(exc: Exception):
    if isinstance(exc, UnsupportedCapability):
        raise HTTPException(status_code=422,
                            detail={"code": "unsupported_capability",
                                    "message": str(exc)})
    if isinstance(exc, ProviderError):
        raise HTTPException(status_code=502,
                            detail={"code": exc.category, "message": str(exc)})
    raise exc


@router.get("/providers")
def list_telephony_providers(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Capability registry + this org's configured provider."""
    configured = call_engine.org_provider(db, tenant.organization_id)
    connected = {}
    for p in ("twilio", "vonage", "telnyx"):
        try:
            from app.tenant_integrations.service import get_tenant_credential
            creds = get_tenant_credential(db, tenant.organization_id, p) or {}
            connected[p] = bool(creds)
        except Exception:
            connected[p] = False
    return {
        "configured_provider": configured,
        "simulator_enabled": call_engine.simulator_allowed(),
        "managed_calling_enabled": bool(
            __import__("app.config", fromlist=["settings"]).settings
            .telephony_managed_calling_enabled),
        "providers": [
            {**p, "connected": connected.get(p["provider"], p["provider"] == configured)}
            for p in list_providers()
        ],
    }


@router.get("/providers/{provider}/verify")
def verify_provider(
    provider: str,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    try:
        adapter = resolve_adapter(db, tenant.organization_id, provider)
    except Exception as exc:
        _provider_error(exc)
    try:
        return adapter.verify_credentials()
    except Exception as exc:
        _provider_error(exc)


@router.get("/providers/{provider}/health")
def provider_health(
    provider: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    try:
        adapter = resolve_adapter(db, tenant.organization_id, provider)
    except Exception as exc:
        _provider_error(exc)
    try:
        return adapter.health_check()
    except Exception as exc:
        _provider_error(exc)


# ------------------------------ phone numbers -----------------------------

@router.get("/numbers")
def list_phone_numbers(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(TelephonyPhoneNumber).where(
        TelephonyPhoneNumber.organization_id == tenant.organization_id
    ).order_by(TelephonyPhoneNumber.created_at)).all())


@router.post("/numbers", status_code=status.HTTP_201_CREATED)
def register_phone_number(
    data: PhoneNumberCreate,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Register an org-owned number (BYOC import or provisioned)."""
    try:
        e164 = normalize_e164(data.e164)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    info = inspect_number(e164)
    existing = db.scalar(select(TelephonyPhoneNumber).where(
        TelephonyPhoneNumber.organization_id == tenant.organization_id,
        TelephonyPhoneNumber.e164 == e164))
    if existing:
        raise HTTPException(status_code=409, detail="Number already registered.")
    num = TelephonyPhoneNumber(
        organization_id=tenant.organization_id,
        provider=data.provider,
        provider_number_id=data.provider_number_id,
        e164=e164,
        country=info.country_code or None,
        number_type=info.number_type,
        friendly_name=data.friendly_name,
        assigned_user_id=data.assigned_user_id,
        monthly_cost_cents=data.monthly_cost_cents,
        currency=data.currency,
        capabilities=["voice"],
    )
    db.add(num)
    db.commit()
    db.refresh(num)
    return num


@router.get("/numbers/search")
def search_provider_numbers(
    country: str | None = None,
    area_code: str | None = None,
    limit: int = 10,
    provider: str | None = None,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Search purchasable numbers on the org's provider (read-only)."""
    try:
        adapter = call_engine.resolve_org_adapter(db, tenant.organization_id, provider)
        return {"provider": adapter.provider, "numbers":
                adapter.search_numbers(country=country, area_code=area_code,
                                       limit=min(limit, 50))}
    except Exception as exc:
        _provider_error(exc)


@router.post("/numbers/{number_id}/assign")
def assign_phone_number(
    number_id: str,
    data: PhoneNumberAssign,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    num = db.scalar(select(TelephonyPhoneNumber).where(
        TelephonyPhoneNumber.id == number_id,
        TelephonyPhoneNumber.organization_id == tenant.organization_id))
    if not num:
        raise HTTPException(status_code=404, detail="Number not found.")
    num.assigned_user_id = data.assigned_user_id
    if data.inbound_route:
        num.inbound_route = data.inbound_route
    db.commit()
    return num


@router.post("/numbers/{number_id}/release")
def release_phone_number(
    number_id: str,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    num = db.scalar(select(TelephonyPhoneNumber).where(
        TelephonyPhoneNumber.id == number_id,
        TelephonyPhoneNumber.organization_id == tenant.organization_id))
    if not num:
        raise HTTPException(status_code=404, detail="Number not found.")
    num.status = "released"
    db.commit()
    return {"id": num.id, "status": "released"}


# --------------------------------- SIP trunks ------------------------------

@router.get("/trunks")
def list_sip_trunks(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    trunks = db.scalars(select(TelephonySipTrunk).where(
        TelephonySipTrunk.organization_id == tenant.organization_id)).all()
    return [{
        "id": t.id, "name": t.name, "host": t.host, "port": t.port,
        "transport": t.transport, "auth_type": t.auth_type,
        "username": t.username, "caller_ids": t.caller_ids,
        "allowed_prefixes": t.allowed_prefixes,
        "max_channels": t.max_channels, "is_active": t.is_active,
        "has_password": bool(t.password_encrypted),
        "sync_status": t.sync_status, "sync_error": t.sync_error,
        "last_sync_at": t.last_sync_at.isoformat() if t.last_sync_at else None,
    } for t in trunks]


@router.post("/trunks/{trunk_id}/sync")
def sync_sip_trunk(
    trunk_id: str,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Provision this trunk to the Asterisk engine and verify it loaded."""
    from app.telephony import asterisk_provisioner
    trunk = db.scalar(select(TelephonySipTrunk).where(
        TelephonySipTrunk.id == trunk_id,
        TelephonySipTrunk.organization_id == tenant.organization_id))
    if not trunk:
        raise HTTPException(status_code=404, detail="Trunk not found.")
    asterisk_provisioner.sync_trunk(db, trunk)
    db.refresh(trunk)
    return {"id": trunk.id, "sync_status": trunk.sync_status,
            "sync_error": trunk.sync_error}


@router.post("/trunks-sync-all")
def sync_all_sip_trunks(
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Reconcile every trunk + extension for this org against the engine."""
    from app.telephony import asterisk_provisioner
    trunks = db.scalars(select(TelephonySipTrunk).where(
        TelephonySipTrunk.organization_id == tenant.organization_id)).all()
    results = [asterisk_provisioner.sync_trunk(db, t) for t in trunks]
    return {"synced": len(results),
            "statuses": {t.id: t.sync_status for t in results}}


# ------------------------------ agent extensions --------------------------

@router.get("/extensions")
def list_extensions(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.telephony.models import TelephonyExtension
    rows = db.scalars(select(TelephonyExtension).where(
        TelephonyExtension.organization_id == tenant.organization_id)).all()
    return [{"id": e.id, "extension": e.extension,
             "display_name": e.display_name, "is_active": e.is_active,
             "sync_status": e.sync_status, "user_id": e.user_id}
            for e in rows]


@router.post("/extensions", status_code=status.HTTP_201_CREATED)
def provision_extension(
    data: dict | None = None,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Get-or-create the caller's SIP WebRTC endpoint on Asterisk.

    Returns SIP credentials for the SIP.js softphone. Passwords are returned
    once here over TLS; they are stored encrypted at rest.
    """
    from app.telephony import asterisk_provisioner
    from app.telephony.models import TelephonyExtension
    from app.auth.security import decrypt_token
    target_user = (data or {}).get("user_id") or tenant.user_id
    if target_user != tenant.user_id and tenant.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="Cannot provision for other users.")
    try:
        ext = asterisk_provisioner.provision_extension(
            db, tenant.organization_id, target_user,
            display_name=(data or {}).get("display_name"))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {
        "id": ext.id, "extension": ext.extension,
        "sip_username": ext.sip_username,
        "sip_password": decrypt_token(ext.password_encrypted),
        "display_name": ext.display_name,
        "sync_status": ext.sync_status,
    }


@router.post("/trunks", status_code=status.HTTP_201_CREATED)
def create_sip_trunk(
    data: SipTrunkCreate,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """BYO SIP trunk config. Password is encrypted; engine provisioning is
    handled by the Asterisk sync job (record validated + stored here)."""
    host = data.host.strip().lower()
    if "://" in host or "@" in host or any(c.isspace() for c in host):
        raise HTTPException(status_code=422, detail="Invalid SIP host.")
    caller_ids = []
    for cid in data.caller_ids:
        try:
            caller_ids.append(normalize_e164(cid))
        except ValueError:
            raise HTTPException(status_code=422,
                                detail=f"Invalid caller ID: {cid}")
    trunk = TelephonySipTrunk(
        organization_id=tenant.organization_id,
        name=data.name.strip(),
        host=host,
        port=data.port,
        transport=data.transport,
        auth_type=data.auth_type,
        username=data.username.strip() if data.username else None,
        password_encrypted=(encrypt_token(data.password)
                            if data.password else None),
        caller_ids=caller_ids,
        allowed_prefixes=[p.strip() for p in data.allowed_prefixes if p.strip()],
        max_channels=data.max_channels,
    )
    db.add(trunk)
    db.commit()
    db.refresh(trunk)
    return {"id": trunk.id, "name": trunk.name, "host": trunk.host,
            "port": trunk.port, "is_active": trunk.is_active,
            "provisioning": "pending_engine_sync"}


@router.delete("/trunks/{trunk_id}")
def delete_sip_trunk(
    trunk_id: str,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    trunk = db.scalar(select(TelephonySipTrunk).where(
        TelephonySipTrunk.id == trunk_id,
        TelephonySipTrunk.organization_id == tenant.organization_id))
    if not trunk:
        raise HTTPException(status_code=404, detail="Trunk not found.")
    db.delete(trunk)
    db.commit()
    return {"deleted": True}


# ------------------------------- call control -----------------------------

@router.post("/calls", response_model=CallResponse, status_code=status.HTTP_201_CREATED)
def dial_call_engine(
    data: CallDialRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Real outbound call through the configured carrier (policy-enforced)."""
    try:
        return call_engine.initiate_outbound_call(
            db, tenant.organization_id, tenant.user_id,
            to_number=data.to_number, from_number=data.from_number,
            lead_id=data.lead_id, deal_id=data.deal_id,
            provider=data.provider)
    except PolicyViolation as exc:
        _policy_error(exc)
    except (ProviderError, UnsupportedCapability) as exc:
        _provider_error(exc)


@router.post("/calls/{call_id}/hold", response_model=CallResponse)
def hold_call(
    call_id: str,
    data: CallHoldRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return call_engine.hold_call(db, tenant.organization_id, call_id,
                                 on_hold=data.on_hold)


@router.post("/calls/{call_id}/transfer", response_model=CallResponse)
def transfer_call(
    call_id: str,
    data: CallTransferRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    try:
        return call_engine.transfer_call(db, tenant.organization_id, call_id,
                                         target=data.target)
    except PolicyViolation as exc:
        _policy_error(exc)


@router.post("/calls/{call_id}/notes")
def add_call_note(
    call_id: str,
    data: CallNoteRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.telephony.models import CallRecord
    call = db.scalar(select(CallRecord).where(
        CallRecord.id == call_id,
        CallRecord.organization_id == tenant.organization_id))
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")
    stamp = datetime.now(timezone.utc).strftime("%H:%M")
    call.notes = ((call.notes or "") + f"\n[{stamp}] {data.note}").strip()
    db.commit()
    return {"call_id": call.id, "notes": call.notes}


def _call_or_404(db: Session, org_id: str, call_id: str):
    from app.telephony.models import CallRecord
    call = db.scalar(select(CallRecord).where(
        CallRecord.id == call_id,
        CallRecord.organization_id == org_id))
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")
    return call


def _serve_stored_recording(call):
    from pathlib import Path
    from fastapi.responses import FileResponse
    from app.telephony.recording_pipeline import recording_file_for_call
    from app.telephony.recording_retrieval import MIME_BY_SUFFIX
    path = recording_file_for_call(call)
    if path is None:
        raise HTTPException(status_code=404, detail="Recording file unavailable.")
    suffix = Path(call.recording_path or "").suffix.lower()
    media_type = MIME_BY_SUFFIX.get(suffix, "audio/wav")
    return FileResponse(str(path), media_type=media_type,
                        filename=f"call-{call.id}{suffix or '.wav'}")


@router.get("/calls/{call_id}/recording")
def get_call_recording(
    call_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    call = _call_or_404(db, tenant.organization_id, call_id)
    if call.recording_path:
        # Locally stored recording — stream through the API so tenant
        # isolation and authorization are always enforced.
        return _serve_stored_recording(call)
    if not call.recording_url:
        raise HTTPException(status_code=404, detail="No recording available.")
    return {"call_id": call.id, "recording_url": call.recording_url,
            "recording": "provider_managed"}


@router.get("/calls/{call_id}/recording/file")
def get_call_recording_file(
    call_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Authorized audio playback for stored recordings."""
    call = _call_or_404(db, tenant.organization_id, call_id)
    if not call.recording_path:
        raise HTTPException(status_code=404, detail="No stored recording available.")
    return _serve_stored_recording(call)


@router.post("/calls/{call_id}/recording/retrieve")
def retrieve_call_recording(
    call_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Download the provider recording with provider authentication into tenant storage."""
    from app.telephony.recording_retrieval import (
        RecordingRetrievalError,
        retrieve_provider_recording,
    )
    try:
        result = retrieve_provider_recording(
            db, tenant.organization_id, call_id,
            actor_id=tenant.user_id,
        )
    except RecordingRetrievalError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    # Feed the stored audio into the existing transcription/summary/facts pipeline.
    try:
        from app.telephony.recording_pipeline import queue_recording_pipeline
        queue_recording_pipeline.delay(call_id)
    except Exception:
        pass
    return result


@router.delete("/calls/{call_id}/recording")
def delete_call_recording(
    call_id: str,
    tenant: TenantContext = Depends(require_role("manager")),
    db: Session = Depends(get_db),
):
    from app.telephony.recording_retrieval import (
        RecordingRetrievalError,
        delete_call_recording as delete_service,
    )
    try:
        return delete_service(
            db, tenant.organization_id, call_id,
            actor_id=tenant.user_id,
        )
    except RecordingRetrievalError as exc:
        raise HTTPException(status_code=exc.http_status, detail=str(exc)) from exc


@router.post("/recordings/purge")
def purge_expired_call_recordings(
    older_than_days: int = 30,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Retention cleanup for stored call recordings in this organization."""
    from app.telephony.recording_retrieval import (
        RecordingRetrievalError,
        purge_expired_recordings,
    )
    try:
        return purge_expired_recordings(
            db, tenant.organization_id, older_than_days,
            actor_id=tenant.user_id,
        )
    except RecordingRetrievalError as exc:
        raise HTTPException(status_code=exc.http_status, detail=str(exc)) from exc


@router.get("/calls/{call_id}/transcript")
def get_call_transcript(
    call_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.telephony.models import CallRecord
    call = db.scalar(select(CallRecord).where(
        CallRecord.id == call_id,
        CallRecord.organization_id == tenant.organization_id))
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")
    return {"call_id": call.id, "transcript": call.transcript,
            "ai_summary": call.ai_summary, "sentiment": call.sentiment,
            "available": bool(call.transcript)}


@router.get("/calls/{call_id}/analysis")
def get_call_analysis(
    call_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    from app.telephony.models import CallRecord
    call = db.scalar(select(CallRecord).where(
        CallRecord.id == call_id,
        CallRecord.organization_id == tenant.organization_id))
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")
    return {
        "call_id": call.id,
        "ai_summary": call.ai_summary,
        "sentiment": call.sentiment,
        "disposition_code": call.disposition_code,
        "billable_seconds": call.billable_seconds,
        "hangup_cause": call.hangup_cause,
        "error_category": call.error_category,
        "provider": call.provider,
        "simulated": call.simulated,
    }


# --------------------------------- blocklist -------------------------------

@router.get("/blocklist")
def list_blocklist(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(CallBlocklist).where(
        CallBlocklist.organization_id == tenant.organization_id)).all())


@router.post("/blocklist", status_code=status.HTTP_201_CREATED)
def add_blocklist_entry(
    data: CallBlockRequest,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    try:
        e164 = normalize_e164(data.phone_e164)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    existing = db.scalar(select(CallBlocklist).where(
        CallBlocklist.organization_id == tenant.organization_id,
        CallBlocklist.phone_e164 == e164))
    if existing:
        raise HTTPException(status_code=409, detail="Already blocked.")
    entry = CallBlocklist(organization_id=tenant.organization_id,
                          phone_e164=e164, reason=data.reason)
    db.add(entry)
    db.commit()
    return entry


@router.delete("/blocklist/{entry_id}")
def remove_blocklist_entry(
    entry_id: str,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    entry = db.scalar(select(CallBlocklist).where(
        CallBlocklist.id == entry_id,
        CallBlocklist.organization_id == tenant.organization_id))
    if not entry:
        raise HTTPException(status_code=404, detail="Entry not found.")
    db.delete(entry)
    db.commit()
    return {"deleted": True}


# --------------------------------- webhooks -------------------------------

@router.post("/webhooks/{provider}")
async def provider_webhook(provider: str, request: Request,
                           db: Session = Depends(get_db)):
    """Public carrier webhook endpoint. Signature-verified per provider;
    events normalized + deduplicated into the call state machine. Tenant
    identity comes from trusted provider payload fields, never from
    caller-supplied org ids (except the dev-only simulator)."""
    if provider not in CAPABILITIES:
        raise HTTPException(status_code=404, detail="Unknown provider.")
    body = await request.body()
    url = str(request.url)
    headers = {k.lower(): v for k, v in request.headers.items()}

    adapter, _org_id = call_engine.resolve_webhook_adapter(db, provider, body)
    if adapter is None:
        raise HTTPException(status_code=404, detail="Provider not configured.")

    try:
        verified = adapter.verify_webhook(headers=headers, body=body, url=url)
    except Exception:
        verified = False
    if not verified:
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")

    content_type = request.headers.get("content-type", "")
    events = adapter.normalize_event(body=body, content_type=content_type)
    results = [call_engine.apply_provider_event(
        db, provider=provider, adapter=adapter, event=ev) for ev in events]
    return {"received": len(events), "results": results}
