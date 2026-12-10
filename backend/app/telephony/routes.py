from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_current_user, get_tenant_context, require_role
from app.auth.models import User
from app.database import get_db
from app.telephony.schemas import (
    CallInitiate,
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
    return service.initiate_call(db, tenant.organization_id, tenant.user_id, data)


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


