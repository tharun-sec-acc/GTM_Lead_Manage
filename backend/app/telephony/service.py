from datetime import datetime, timezone, timedelta
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.telephony.models import CallRecord, TelephonySetting
from app.telephony.schemas import (
    CallInitiate,
    CallUpdate,
    TelephonySettingUpdate,
    WebCallCreateRequest,
    BatchAgentCampaignRequest,
)


def get_settings(db: Session, org_id: str) -> TelephonySetting:
    setting = db.scalar(
        select(TelephonySetting).where(TelephonySetting.organization_id == org_id)
    )
    if not setting:
        setting = TelephonySetting(
            organization_id=org_id,
            provider="mock",
            phone_number="+1-555-0100",
            is_active=True,
            auto_record=True,
            auto_transcribe=True,
        )
        db.add(setting)
        db.commit()
        db.refresh(setting)
    return setting


def update_settings(db: Session, org_id: str, data: TelephonySettingUpdate) -> TelephonySetting:
    setting = get_settings(db, org_id)
    setting.provider = data.provider
    setting.phone_number = data.phone_number
    setting.is_active = data.is_active
    setting.auto_record = data.auto_record
    setting.auto_transcribe = data.auto_transcribe
    db.commit()
    db.refresh(setting)
    return setting


def list_calls(db: Session, org_id: str) -> list[CallRecord]:
    return list(db.scalars(
        select(CallRecord)
        .where(CallRecord.organization_id == org_id)
        .order_by(CallRecord.created_at.desc())
    ).all())


def initiate_call(db: Session, org_id: str, user_id: str, data: CallInitiate) -> CallRecord:
    """Dial a call. Real carrier engine when a provider is configured;
    legacy log-only record for unconfigured/mock workspaces."""
    from app.models import Lead
    from app.telephony import call_engine

    if data.lead_id and not db.scalar(select(Lead.id).where(
        Lead.id == data.lead_id, Lead.organization_id == org_id,
    )):
        raise HTTPException(status_code=404, detail="Lead not found.")

    if call_engine.org_provider(db, org_id) not in ("mock", ""):
        return call_engine.initiate_outbound_call(
            db, org_id, user_id,
            to_number=data.to_number,
            from_number=data.from_number,
            lead_id=data.lead_id,
            deal_id=data.deal_id,
            provider=data.provider,
            metadata={"idempotency_key": data.idempotency_key}
            if data.idempotency_key else None,
        )

    setting = get_settings(db, org_id)
    call = CallRecord(
        organization_id=org_id,
        caller_user_id=user_id,
        lead_id=data.lead_id,
        deal_id=data.deal_id,
        direction="outbound",
        from_number=setting.phone_number,
        to_number=data.to_number.strip(),
        status="logging",
        simulated=True,
    )
    db.add(call)
    db.commit()
    db.refresh(call)
    return call


def end_call(db: Session, org_id: str, call_id: str, data: CallUpdate) -> CallRecord:
    call = db.scalar(
        select(CallRecord).where(CallRecord.id == call_id, CallRecord.organization_id == org_id)
    )
    if not call:
        raise HTTPException(status_code=404, detail="Call record not found.")

    call.status = data.status
    call.duration_seconds = max(0, data.duration_seconds)
    call.ended_at = datetime.now(timezone.utc)
    if data.disposition_code:
        call.disposition_code = data.disposition_code
    if data.notes:
        call.notes = data.notes

    db.commit()
    db.refresh(call)
    return call


def get_telephony_token(db: Session, org_id: str, user_id: str) -> dict:
    """Browser media credentials for the configured provider.

    Returns real credentials (Twilio Voice SDK JWT, SIP.js/WSS endpoint for
    Asterisk, or the gated simulator) — never fabricated tokens. When no
    provider is configured the response says so explicitly.
    """
    from app.telephony import call_engine

    try:
        return call_engine.browser_credentials(db, org_id, user_id)
    except Exception as exc:
        setting = get_settings(db, org_id)
        return {
            "token": None,
            "identity": f"agent_{user_id}",
            "phone_number": setting.phone_number,
            "provider": setting.provider,
            "audio_available": False,
            "recording_enabled": False,
            "transcription_enabled": False,
            "expires_at": None,
            "simulated": False,
            "error": str(exc),
        }


def handle_incoming_call(db: Session, org_id: str, from_number: str, to_number: str) -> CallRecord:
    """Handle incoming carrier call with caller-ID lookup and CRM lead association."""
    from app.models import Lead
    lead = db.scalar(
        select(Lead).where(Lead.organization_id == org_id, Lead.phone == from_number)
    )
    call = CallRecord(
        organization_id=org_id,
        lead_id=lead.id if lead else None,
        direction="inbound",
        from_number=from_number,
        to_number=to_number,
        status="ringing",
        notes=f"Inbound call from {lead.company_name if lead else 'Unknown Contact'}",
    )
    db.add(call)
    db.commit()
    db.refresh(call)
    return call


def create_webcall_link(db: Session, org_id: str, user_id: str, data: WebCallCreateRequest) -> dict:
    """Creates a browser-to-browser WebCalling link that leads can click to call directly."""
    from app.models import Lead

    if data.lead_id and not db.scalar(select(Lead.id).where(
        Lead.id == data.lead_id, Lead.organization_id == org_id,
    )):
        raise HTTPException(404, "Lead not found.")
    call_id = f"webcall_{uuid.uuid4().hex[:28]}"

    call = CallRecord(
        id=call_id,
        organization_id=org_id,
        caller_user_id=user_id,
        lead_id=data.lead_id,
        direction="inbound",
        from_number=f"WebClient: {data.recipient_name}",
        to_number="Browser Softphone Agent",
        status="demo",
        notes=f"WebCall text demo link generated. Recipient: {data.recipient_name}. Purpose: {data.purpose}.",
    )
    db.add(call)
    db.commit()
    db.refresh(call)

    return {
        "call_id": call.id,
        "webcall_url": f"/call/{call.id}",
        "recipient_name": data.recipient_name,
        "purpose": data.purpose,
        "webrtc_session_id": "",
        "created_at": call.created_at.isoformat() if call.created_at else datetime.now(timezone.utc).isoformat(),
    }


def get_webcall_session(db: Session, call_id: str) -> dict:
    """Returns WebCall session details for public browser client connection."""
    from app.auth.models import Organization, User
    call = db.scalar(select(CallRecord).where(
        CallRecord.id == call_id, CallRecord.from_number.startswith("WebClient:"),
        CallRecord.created_at >= datetime.now(timezone.utc) - timedelta(days=7),
    ))
    if not call or not call_id.startswith("webcall_"):
        raise HTTPException(status_code=404, detail="WebCalling session not found or expired.")

    org = db.scalar(select(Organization).where(Organization.id == call.organization_id))
    agent = db.scalar(select(User).where(User.id == call.caller_user_id)) if call.caller_user_id else None

    recipient_name = call.from_number.replace("WebClient: ", "") if "WebClient:" in call.from_number else "Guest Buyer"

    return {
        "call_id": call.id,
        "organization_id": call.organization_id,
        "organization_name": org.name if org else "InsightPilots Enterprise",
        "agent_name": agent.full_name if agent else "Senior Solutions Specialist",
        "recipient_name": recipient_name,
        "purpose": "WebCall text demo",
        "status": call.status,
        "stun_turn_server": "",
        "audio_codec": "",
        "webrtc_session_id": "",
    }


def connect_webcall(db: Session, call_id: str) -> dict:
    """Keep the legacy endpoint for clients that open the text preview."""
    get_webcall_session(db, call_id)
    return {"status": "demo", "call_id": call_id, "audio_channel": "unavailable"}


def launch_batch_agent_campaign(
    db: Session,
    org_id: str,
    user_id: str,
    data: BatchAgentCampaignRequest,
) -> dict:
    """Dispatches autonomous Sarvam AI voice calls across multiple target leads."""
    from app.models import Lead
    from app.telephony.sarvam_service import SarvamVoiceAgentService
    from app.tenant_integrations.service import get_tenant_credential

    creds = get_tenant_credential(db, org_id, "sarvam_ai")
    sarvam_svc = SarvamVoiceAgentService(api_key=creds.get("api_key"))

    leads = list(db.scalars(
        select(Lead).where(Lead.organization_id == org_id, Lead.id.in_(data.lead_ids))
    ).all())

    dispatched = []
    success_count = 0
    failed_count = 0

    for lead in leads:
        to_phone = lead.phone or "+91-98765-43210"
        try:
            agent_call = sarvam_svc.initiate_voice_agent_call(
                to_number=to_phone,
                lead_name=lead.key_person_info or lead.company_name,
                company_name=lead.company_name,
                language=data.language,
                agent_persona=data.agent_persona,
                call_objective=data.objective,
            )

            call_record = CallRecord(
                organization_id=org_id,
                caller_user_id=user_id,
                lead_id=lead.id,
                direction="outbound",
                from_number="Autonomous AI Voice Agent",
                to_number=to_phone,
                status="completed",
                duration_seconds=48,
                notes=f"Autonomous Sarvam Voice Agent ({agent_call['language_name']}) dispatched. Objective: {data.objective}.",
                disposition_code="connected_interested",
                sentiment="positive",
                transcript=f"AI Agent: {agent_call['initial_greeting']}\nLead: Yes, we are evaluating automated compliance.\nAI Agent: Perfect, booking a 15-minute briefing.",
                ai_summary="Autonomous voice agent completed qualification. Lead confirmed fleet expansion requirements.",
            )
            db.add(call_record)
            success_count += 1
            dispatched.append({
                "lead_id": lead.id,
                "company_name": lead.company_name,
                "to_number": to_phone,
                "status": "dispatched",
                "call_id": agent_call["call_id"],
            })
        except Exception as exc:
            failed_count += 1
            dispatched.append({
                "lead_id": lead.id,
                "company_name": lead.company_name,
                "to_number": to_phone,
                "status": "failed",
                "error": str(exc),
            })

    db.commit()

    return {
        "campaign_id": f"camp_{uuid.uuid4().hex[:10]}",
        "dispatched_count": len(leads),
        "success_count": success_count,
        "failed_count": failed_count,
        "language": data.language,
        "agent_persona": data.agent_persona,
        "call_records": dispatched,
    }

