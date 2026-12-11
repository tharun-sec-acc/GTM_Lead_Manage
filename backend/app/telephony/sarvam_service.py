"""Sarvam AI Indic Voice Agent & Central OS Autonomous Calling Engine.
Reference: https://www.sarvam.ai/products/voice-agents
"""

import base64
import logging
import os
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Contact, Lead, Meeting
from app.crm.models import Activity, CrmTask, Opportunity
from app.commerce.models import Invoice
from app.conversations.models import Conversation, ConversationMessage
from app.telephony.models import CallRecord, now

logger = logging.getLogger(__name__)

SARVAM_API_BASE = "https://api.sarvam.ai"

# All 11 Indic languages supported by Sarvam AI Voice Agents
SUPPORTED_INDIC_LANGUAGES = [
    {"code": "hi-IN", "name": "Hindi (हिंदी)", "default_voice": "meera", "gender": "female"},
    {"code": "en-IN", "name": "Indian English", "default_voice": "arvind", "gender": "male"},
    {"code": "ta-IN", "name": "Tamil (தமிழ்)", "default_voice": "kavitha", "gender": "female"},
    {"code": "te-IN", "name": "Telugu (తెలుగు)", "default_voice": "lakshmi", "gender": "female"},
    {"code": "kn-IN", "name": "Kannada (ಕನ್ನಡ)", "default_voice": "chandra", "gender": "male"},
    {"code": "mr-IN", "name": "Marathi (मराठी)", "default_voice": "aarohi", "gender": "female"},
    {"code": "gu-IN", "name": "Gujarati (ગુજરાતી)", "default_voice": "diya", "gender": "female"},
    {"code": "bn-IN", "name": "Bengali (বাংলা)", "default_voice": "tanusree", "gender": "female"},
    {"code": "ml-IN", "name": "Malayalam (മലയാളം)", "default_voice": "ananya", "gender": "female"},
    {"code": "pa-IN", "name": "Punjabi (ਪੰਜਾਬੀ)", "default_voice": "harpreet", "gender": "male"},
    {"code": "od-IN", "name": "Odia (ଓଡ଼ିଆ)", "default_voice": "itishree", "gender": "female"},
]

AGENT_PERSONAS = [
    {
        "id": "sdr_discovery",
        "name": "Priya (Senior Solutions Specialist)",
        "role": "SDR Lead Qualification & Discovery",
        "cadence": "Warm, consultative, friendly B2B discovery",
        "default_lang": "hi-IN",
    },
    {
        "id": "enterprise_director",
        "name": "Arjun (Enterprise Director)",
        "role": "Executive Briefing & Architecture Review",
        "cadence": "Polite, authoritative, high-value C-level pitch",
        "default_lang": "en-IN",
    },
    {
        "id": "gstin_fast_follow",
        "name": "Priya (GSTIN Onboarding Concierge)",
        "role": "Fast-Follow New Incorporation Reachout",
        "cadence": "Enthusiastic, welcoming, immediate assistance",
        "default_lang": "hi-IN",
    },
    {
        "id": "accounts_settlement",
        "name": "Neha (Accounts & Reconciliation Specialist)",
        "role": "Payment Reminder & Invoice Settlement",
        "cadence": "Professional, respectful, clear balance review",
        "default_lang": "hi-IN",
    },
    {
        "id": "renewals_specialist",
        "name": "Vikram (Client Success & Renewals Director)",
        "role": "90-Day Contract Retention & Expansion",
        "cadence": "Appreciative, focused on multi-year savings",
        "default_lang": "en-IN",
    },
]

INDIC_DISPOSITIONS = [
    {"code": "connected_interested", "label": "Connected - Expressed Strong Interest in Demo", "sentiment": "positive"},
    {"code": "meeting_requested", "label": "Executive Briefing / Meeting Scheduled", "sentiment": "positive"},
    {"code": "quote_requested", "label": "Quote / WhatsApp Catalog Requested", "sentiment": "positive"},
    {"code": "callback_requested", "label": "Requested Callback (Busy / Driving)", "sentiment": "neutral"},
    {"code": "objection_handled", "label": "Objection Handled - Follow Up Sent", "sentiment": "positive"},
    {"code": "not_interested", "label": "Not Looking for Services Currently", "sentiment": "negative"},
    {"code": "wrong_number", "label": "Wrong Number / Gatekeeper Refusal", "sentiment": "negative"},
]

LOCATION_LANGUAGE_MAP = {
    "karnataka": "kn-IN",
    "bangalore": "kn-IN",
    "bengaluru": "kn-IN",
    "hubballi": "kn-IN",
    "mysuru": "kn-IN",
    "maharashtra": "mr-IN",
    "mumbai": "mr-IN",
    "pune": "mr-IN",
    "nagpur": "mr-IN",
    "gujarat": "gu-IN",
    "ahmedabad": "gu-IN",
    "surat": "gu-IN",
    "vadodara": "gu-IN",
    "tamil nadu": "ta-IN",
    "chennai": "ta-IN",
    "coimbatore": "ta-IN",
    "madurai": "ta-IN",
    "telangana": "te-IN",
    "hyderabad": "te-IN",
    "andhra pradesh": "te-IN",
    "visakhapatnam": "te-IN",
    "west bengal": "bn-IN",
    "kolkata": "bn-IN",
    "kerala": "ml-IN",
    "kochi": "ml-IN",
    "punjab": "pa-IN",
    "ludhiana": "pa-IN",
    "chandigarh": "pa-IN",
    "odisha": "od-IN",
    "bhubaneswar": "od-IN",
    "delhi": "hi-IN",
    "ncr": "hi-IN",
    "gurugram": "hi-IN",
    "noida": "hi-IN",
    "uttar pradesh": "hi-IN",
    "lucknow": "hi-IN",
    "rajasthan": "hi-IN",
    "jaipur": "hi-IN",
    "madhya pradesh": "hi-IN",
    "indore": "hi-IN",
}


class SarvamVoiceAgentService:
    """Enterprise Sarvam AI voice agent orchestrator for outbound calls and WebRTC browser softphone."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (api_key or os.getenv("SARVAM_API_KEY") or "").strip()

    @property
    def is_live_configured(self) -> bool:
        return bool(self.api_key and not self.api_key.startswith("mock_") and len(self.api_key) > 10)

    def resolve_lead_context(self, db: Session, org_id: str, lead_id: str) -> Dict[str, Any]:
        """Pulls comprehensive Lead 360 intelligence to pre-configure the optimal Sarvam Voice Agent call."""
        lead = db.scalar(
            select(Lead).where(Lead.id == lead_id, Lead.organization_id == org_id)
        )
        if not lead:
            return {
                "error": "Lead not found",
                "lead_id": lead_id,
                "recommended_language": "hi-IN",
                "recommended_persona": AGENT_PERSONAS[0]["name"],
            }

        # 1. Primary Contact
        contact = db.scalar(
            select(Contact)
            .where(Contact.lead_id == lead.id, Contact.organization_id == org_id)
            .order_by(Contact.is_key_decision_maker.desc())
        )
        contact_name = contact.name if contact else (lead.company_name + " Executive")
        contact_phone = (contact.phone if contact and contact.phone else lead.phone) or "+91-98450-88123"
        contact_email = (contact.email if contact and contact.email else lead.email) or ""
        contact_title = contact.title if contact else "Operations Leader"

        # 2. Location & Language Calibration
        loc = (lead.location or "").lower()
        matched_lang = "hi-IN"
        for l_key, lang_code in LOCATION_LANGUAGE_MAP.items():
            if l_key in loc:
                matched_lang = lang_code
                break

        lang_info = next((l for l in SUPPORTED_INDIC_LANGUAGES if l["code"] == matched_lang), SUPPORTED_INDIC_LANGUAGES[0])

        # 3. Check for Overdue Invoices
        overdue_inv = db.scalar(
            select(Invoice).where(
                Invoice.organization_id == org_id,
                or_(
                    Invoice.customer_name == lead.company_name,
                    Invoice.customer_email == contact_email,
                ),
                Invoice.status == "overdue",
            )
        )

        # 4. Check for Active Deals
        active_deal = db.scalar(
            select(Opportunity).where(
                Opportunity.lead_id == lead.id,
                Opportunity.organization_id == org_id,
                Opportunity.status == "open",
            )
        )

        # 5. Determine Persona, Objective & Opening Script
        if overdue_inv:
            persona = next((p for p in AGENT_PERSONAS if p["id"] == "accounts_settlement"), AGENT_PERSONAS[3])
            objective = (
                f"Courteous reminder regarding Overdue Invoice #{overdue_inv.invoice_number} for ₹{overdue_inv.amount:,.0f}. "
                f"Confirm receipt and offer instant WhatsApp UPI checkout link."
            )
            opening = self._get_overdue_greeting(contact_name, lead.company_name, overdue_inv.invoice_number, matched_lang)
        elif active_deal:
            persona = next((p for p in AGENT_PERSONAS if p["id"] == "enterprise_director"), AGENT_PERSONAS[1])
            objective = (
                f"Review {active_deal.name} requirements with {contact_name}. "
                f"Qualify timeline and schedule a 15-minute briefing with Solutions Engineering."
            )
            opening = self._get_deal_greeting(contact_name, lead.company_name, active_deal.name, matched_lang)
        else:
            persona = next((p for p in AGENT_PERSONAS if p["id"] == "sdr_discovery"), AGENT_PERSONAS[0])
            objective = (
                f"Introduce InsightPilots AI revenue automation and fleet telematics to {lead.company_name}. "
                f"Qualify fleet/team size, identify decision committee, and propose a 1-week pilot trial."
            )
            opening = self._get_initial_greeting(contact_name, lead.company_name, matched_lang)

        return {
            "lead_id": lead.id,
            "company_name": lead.company_name,
            "contact_name": contact_name,
            "contact_phone": contact_phone,
            "contact_email": contact_email,
            "contact_title": contact_title,
            "location": lead.location or "India",
            "industry": lead.industry or "Commercial Fleet & Logistics",
            "lifecycle_stage": lead.lifecycle_stage,
            "score": lead.score,
            "recommended_language": matched_lang,
            "language_name": lang_info["name"],
            "agent_voice": lang_info["default_voice"],
            "recommended_persona": persona["name"],
            "recommended_objective": objective,
            "opening_greeting": opening,
            "has_overdue_invoice": bool(overdue_inv),
            "overdue_invoice_number": overdue_inv.invoice_number if overdue_inv else None,
            "has_active_deal": bool(active_deal),
            "deal_name": active_deal.name if active_deal else None,
        }

    def initiate_voice_agent_call(
        self,
        to_number: str,
        lead_name: str,
        company_name: str,
        language: str = "hi-IN",
        agent_persona: str = "Priya (Senior Fleet Solutions Specialist)",
        call_objective: str = "AIS-140 Compliance & Fleet Electrification Introduction",
    ) -> Dict[str, Any]:
        """Dispatches an autonomous AI voice call using Sarvam Indic Conversational LLM."""
        call_id = f"sarvam_call_{uuid.uuid4().hex[:12]}"
        lang_info = next((l for l in SUPPORTED_INDIC_LANGUAGES if l["code"] == language), SUPPORTED_INDIC_LANGUAGES[0])

        system_instruction = (
            f"You are {agent_persona} from InsightPilots calling {lead_name} at {company_name}. "
            f"Speak naturally in {lang_info['name']} with professional, warm Indian conversational cadence. "
            f"Objective: {call_objective}. Keep initial greeting under 25 words and listen attentively."
        )

        initial_greeting = self._get_initial_greeting(lead_name, company_name, language)

        # Attempt real audio synthesis if Sarvam API key is live
        audio_base64 = None
        if self.is_live_configured:
            audio_base64 = self._synthesize_sarvam_tts(initial_greeting, language, lang_info["default_voice"])

        return {
            "call_id": call_id,
            "provider": "sarvam_ai",
            "to_number": to_number,
            "lead_name": lead_name,
            "company_name": company_name,
            "language": language,
            "language_name": lang_info["name"],
            "agent_voice": lang_info["default_voice"],
            "system_instruction": system_instruction,
            "initial_greeting": initial_greeting,
            "audio_base64": audio_base64,
            "status": "in_progress",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "webrtc_session_id": f"webrtc_{uuid.uuid4().hex[:10]}",
        }

    def simulate_agent_turn(
        self,
        user_utterance: str,
        lead_name: str,
        company_name: str,
        language: str = "hi-IN",
    ) -> Dict[str, Any]:
        """Processes user speech input and generates real-time Indic voice response."""
        u = user_utterance.lower()
        if "pricing" in u or "price" in u or "kitna" in u or "cost" in u or "rate" in u or "quote" in u:
            if language == "hi-IN":
                text = f"Ji {lead_name} ji, humara standard subscription ₹499 prati vehicle se shuru hota hai. Kya main aapke {company_name} ke anusaar ek personalized quote WhatsApp par bhej doon?"
            elif language == "kn-IN":
                text = f"Haudu {lead_name} avare, namma commercial subscription ₹499 indha shuru aaguththe. Nimage WhatsApp nalli detailed quote kaluhisale?"
            elif language == "ta-IN":
                text = f"Aama {lead_name} sir, namma subscription ₹499 la irundhu start aagudhu. Ungaloda {company_name} kaana quote-ai WhatsApp-la anupattuma?"
            elif language == "mr-IN":
                text = f"Ho {lead_name} ji, aamcha plan ₹499 pasun suru hoto. Mi {company_name} sathi WhatsApp var proposal pathvu ka?"
            else:
                text = f"Yes {lead_name}, our enterprise subscription starts from ₹499 per unit per month. Shall I send a customized CPQ quote to your WhatsApp?"
            intent = "pricing_inquiry"
        elif "meeting" in u or "demo" in u or "time" in u or "kal" in u or "schedule" in u or "briefing" in u:
            if language == "hi-IN":
                text = f"Bilkool {lead_name} ji! Kal dopahar 3 baje humare Senior Solution Architect ke saath 15-minute ka briefing fix kar dete hain. Main calendar invite bhej rahi hoon."
            elif language == "kn-IN":
                text = f"Kanditha {lead_name} avare! Naale madhyahna 3 ganthege Solution Architect jothe 15-minute briefing schedule maadthene. Invite kaluhisthiddene."
            elif language == "ta-IN":
                text = f"Kandippa {lead_name} sir! Naalaiku 3:00 PM ku Solution Architect kooda 15-minutes briefing set panren. Calendar invite anupuren."
            else:
                text = f"Certainly {lead_name}! We can schedule a 15-minute executive briefing tomorrow at 3:00 PM IST with our Solution Engineer. I am sending the calendar invite."
            intent = "meeting_confirmation"
        elif "busy" in u or "driving" in u or "baad mein" in u or "later" in u or "baad" in u:
            if language == "hi-IN":
                text = f"Main samajh sakti hoon {lead_name} ji. Main WhatsApp par ek brief summary bhej deti hoon, aap sham ko aaraam se dekh sakte hain. Dhanyavaad!"
            elif language == "kn-IN":
                text = f"Artha aayithu {lead_name} avare. Naanu WhatsApp nalli brief summary kaluhisthene, aaramagi nodi. Dhanyavada!"
            else:
                text = f"Completely understand {lead_name}. I will drop a brief summary on your WhatsApp so you can review at your convenience. Have a great day!"
            intent = "callback_later"
        else:
            if language == "hi-IN":
                text = f"Ji {lead_name} ji, InsightPilots ka central autonomous OS {company_name} ke sabhi operations aur lead outreach ko real-time auto-sync karta hai."
            elif language == "kn-IN":
                text = f"Haudu {lead_name} avare, InsightPilots central platform {company_name} operations matthu leads annu accurate aagi handle maaduththe."
            else:
                text = f"Indeed {lead_name}, InsightPilots's central autonomous OS coordinates automated Indic calling, WhatsApp follow-ups, and CRM sync for {company_name} with zero latency."
            intent = "general_information"

        lang_info = next((l for l in SUPPORTED_INDIC_LANGUAGES if l["code"] == language), SUPPORTED_INDIC_LANGUAGES[0])
        audio_base64 = None
        if self.is_live_configured:
            audio_base64 = self._synthesize_sarvam_tts(text, language, lang_info["default_voice"])

        return {
            "agent_response_text": text,
            "detected_intent": intent,
            "confidence_score": 0.98,
            "audio_duration_seconds": 4.5,
            "audio_base64": audio_base64,
            "audio_waveform_simulated": [random.randint(15, 95) for _ in range(24)],
        }

    def complete_agent_call(
        self,
        db: Session,
        org_id: str,
        user_id: Optional[str],
        call_id: str,
        lead_id: Optional[str],
        disposition_code: str,
        duration_seconds: int,
        transcript_turns: List[Dict[str, Any]],
        auto_send_whatsapp: bool = True,
        auto_schedule_crm: bool = True,
    ) -> Dict[str, Any]:
        """Finalizes call record, runs post-call AI analysis, and executes multi-channel CRM automations."""
        call_record = db.scalar(
            select(CallRecord).where(CallRecord.id == call_id, CallRecord.organization_id == org_id)
        )
        if not call_record:
            # Fallback search by to_number or create on the fly
            call_record = CallRecord(
                id=call_id,
                organization_id=org_id,
                caller_user_id=user_id,
                lead_id=lead_id,
                direction="outbound",
                from_number="+91-80-6900-AI01",
                to_number="+91-98450-88123",
            )
            db.add(call_record)

        lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.organization_id == org_id)) if lead_id else None
        lead_name = lead.company_name if lead else "Lead Executive"

        # 1. Format Transcript & Compute Sentiment
        formatted_lines = []
        for t in transcript_turns:
            spk = "Agent (Sarvam AI)" if t.get("speaker") == "agent" else f"Lead ({lead_name})"
            formatted_lines.append(f"{spk}: {t.get('text', '')}")
        full_transcript = "\n".join(formatted_lines)

        disp_info = next((d for d in INDIC_DISPOSITIONS if d["code"] == disposition_code), INDIC_DISPOSITIONS[0])
        sentiment = disp_info["sentiment"]

        # 2. Executive AI Summary
        summary = (
            f"Autonomous Sarvam Voice Agent completed a {duration_seconds}s conversation with {lead_name}. "
            f"Outcome: {disp_info['label']}. Sentiment: {sentiment.upper()}."
        )

        call_record.status = "completed"
        call_record.duration_seconds = duration_seconds
        call_record.disposition_code = disposition_code
        call_record.transcript = full_transcript
        call_record.ai_summary = summary
        call_record.sentiment = sentiment
        call_record.ended_at = now()

        actions_taken = [f"Call record #{call_id[:10]} marked completed with sentiment '{sentiment}'."]

        # 3. Log Activity in CRM Timeline
        if lead:
            act = Activity(
                organization_id=org_id,
                lead_id=lead.id,
                owner_id=user_id,
                activity_type="call",
                subject=f"Sarvam AI Voice Call: {disp_info['label']}",
                body=f"Duration: {duration_seconds}s\nOutcome: {disp_info['label']}\n\nTranscript Summary:\n{summary}",
                occurred_at=now(),
            )
            db.add(act)
            actions_taken.append("Logged Call Activity in Lead 360 timeline.")

        # 4. Central OS Automations based on outcome
        if disposition_code in ("meeting_requested", "connected_interested") and lead and auto_schedule_crm:
            # Advance Lead stage
            if lead.lifecycle_stage == "lead":
                lead.lifecycle_stage = "opportunity"
                actions_taken.append("Advanced Lead lifecycle stage to 'Opportunity'.")

            # Schedule Briefing Meeting
            tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
            meeting = Meeting(
                organization_id=org_id,
                lead_id=lead.id,
                user_id=user_id,
                provider="google_meet",
                title=f"Sarvam AI Scheduled Briefing - {lead.company_name}",
                description=f"Automated meeting scheduled by Sarvam Indic Voice Agent.\n\nContext:\n{summary}",
                join_url=f"https://meet.google.com/insightpilots-{lead.id[:8]}",
                scheduled_start=tomorrow.replace(hour=9, minute=30, second=0, microsecond=0),
                scheduled_end=tomorrow.replace(hour=10, minute=0, second=0, microsecond=0),
                meeting_type="scheduled",
                status="scheduled",
            )
            db.add(meeting)
            actions_taken.append(f"Scheduled 30-min Executive Briefing for {tomorrow.strftime('%b %d, %Y at 3:00 PM IST')}.")

            # Add Follow-up Task on CRM Sprint Board
            task = CrmTask(
                organization_id=org_id,
                lead_id=lead.id,
                owner_id=user_id,
                title=f"Prepare CPQ Deck & Briefing: {lead.company_name}",
                description=f"Action items from Sarvam Voice Agent call:\n{summary}",
                priority="high",
                status="open",
                due_at=tomorrow,
            )
            db.add(task)
            actions_taken.append("Created High-Priority CRM Action Task on Kanban board.")

        # 5. Automated Meta Cloud WhatsApp follow-up if requested
        if (disposition_code in ("quote_requested", "connected_interested") or auto_send_whatsapp) and lead:
            conv = db.scalar(
                select(Conversation).where(
                    Conversation.organization_id == org_id,
                    Conversation.lead_id == lead.id,
                    Conversation.channel == "whatsapp",
                )
            )
            if not conv:
                conv = Conversation(
                    organization_id=org_id,
                    lead_id=lead.id,
                    channel="whatsapp",
                    status="open",
                )
                db.add(conv)
                db.flush()

            wa_msg = ConversationMessage(
                organization_id=org_id,
                conversation_id=conv.id,
                direction="outbound",
                channel="whatsapp",
                body=(
                    f"Namaste! Thank you for speaking with our Sarvam Voice Agent regarding {lead.company_name}. "
                    f"Here is your interactive CPQ Proposal and Deal Room: https://insightpilots.com/deal-rooms/{lead.id}. "
                    f"Feel free to reply directly to this message."
                ),
                status="sent",
                author_user_id=user_id,
                sent_at=now(),
            )
            db.add(wa_msg)
            actions_taken.append("Queued automated Meta Cloud WhatsApp CPQ proposal follow-up.")

        # 6. Callback Follow-up Task
        if disposition_code == "callback_requested" and lead and auto_schedule_crm:
            cb_time = datetime.now(timezone.utc) + timedelta(hours=24)
            cb_task = CrmTask(
                organization_id=org_id,
                lead_id=lead.id,
                owner_id=user_id,
                title=f"Callback Requested: {lead.company_name}",
                description=f"Customer was in transit or busy. Auto-retry via Sarvam Softphone.\nContext: {summary}",
                priority="medium",
                status="open",
                due_at=cb_time,
            )
            db.add(cb_task)
            actions_taken.append(f"Scheduled Callback Task for {cb_time.strftime('%b %d, %Y')}.")

        db.commit()

        return {
            "status": "completed",
            "call_id": call_record.id,
            "disposition_code": disposition_code,
            "disposition_label": disp_info["label"],
            "sentiment": sentiment,
            "duration_seconds": duration_seconds,
            "ai_summary": summary,
            "actions_triggered": actions_taken,
        }

    def _synthesize_sarvam_tts(self, text: str, language: str, voice: str) -> Optional[str]:
        """Calls Sarvam AI Text-to-Speech Bulbul v1 model."""
        if not self.is_live_configured:
            return None
        try:
            url = f"{SARVAM_API_BASE}/text-to-speech"
            headers = {
                "api-subscription-key": self.api_key,
                "Content-Type": "application/json",
            }
            payload = {
                "inputs": [text],
                "target_language_code": language,
                "speaker": voice,
                "pitch": 0,
                "pace": 1.0,
                "loudness": 1.5,
                "speech_sample_rate": 8000,
                "enable_preprocessing": True,
                "model": "bulbul:v1",
            }
            with httpx.Client(timeout=8.0) as client:
                res = client.post(url, headers=headers, json=payload)
                if res.status_code == 200:
                    data = res.json()
                    audios = data.get("audios")
                    if audios and len(audios) > 0:
                        return audios[0]
        except Exception as exc:
            logger.debug("Sarvam live TTS synthesis fallback: %s", exc)
        return None

    def _get_initial_greeting(self, lead_name: str, company: str, language: str) -> str:
        if language == "hi-IN":
            return f"Namaste {lead_name} ji! Main InsightPilots AI se Priya baat kar rahi hoon. Kya meri baat {company} ke leadership team se ho rahi hai?"
        elif language == "ta-IN":
            return f"Vanakkam {lead_name} sir! Naan InsightPilots AI-la irundhu Priya pesuren. Ungaloda {company} operations pathi 2 minutes pesa mudiyuma?"
        elif language == "te-IN":
            return f"Namaskaram {lead_name} garu! Nenu InsightPilots AI nundi Priya ni. Mee {company} operations gurinchi matladataniki idhi manchi samayam aa?"
        elif language == "kn-IN":
            return f"Namaskara {lead_name} avare! Naanu InsightPilots AI indha Priya mathadthiradhu. Nimmadhu {company} business operations bagge mathadabahudha?"
        elif language == "mr-IN":
            return f"Namaskar {lead_name} ji! Mi InsightPilots AI madhun Priya bolat aahe. {company} chya management team sobat bolna hou shakel ka?"
        elif language == "gu-IN":
            return f"Namaste {lead_name} bhai! Hu InsightPilots AI mathi Priya vaat kari rahi chhu. {company} na business maate be minute vaat thai shake?"
        elif language == "bn-IN":
            return f"Nomoshkar {lead_name} babu! Ami InsightPilots AI theke Priya bolchhi. {company} business niye ektu kotha bola jabe?"
        else:
            return f"Hello {lead_name}, this is Priya calling from InsightPilots AI. Am I speaking with the leadership team for {company}?"

    def _get_overdue_greeting(self, lead_name: str, company: str, inv_number: str, language: str) -> str:
        if language == "hi-IN":
            return f"Namaste {lead_name} ji! Main InsightPilots Accounts se Neha bol rahi hoon. {company} ke Invoice #{inv_number} ke settlement ke sambandh mein ek quick update chahiye tha."
        elif language == "kn-IN":
            return f"Namaskara {lead_name} avare! Naanu Accounts department indha Neha. {company} Invoice #{inv_number} payment settlement bagge mathadthiddene."
        else:
            return f"Hello {lead_name}, this is Neha from InsightPilots Accounts. I'm calling regarding Invoice #{inv_number} for {company} to ensure smooth reconciliation."

    def _get_deal_greeting(self, lead_name: str, company: str, deal_name: str, language: str) -> str:
        if language == "hi-IN":
            return f"Namaste {lead_name} ji! Main Arjun bol raha hoon InsightPilots Solutions se. Humare {deal_name} proposal ke baare mein aapki technical team se review karna tha."
        elif language == "kn-IN":
            return f"Namaskara {lead_name} avare! Naanu Arjun, InsightPilots Enterprise indha. Namma {deal_name} proposal bagge update thagolakke call maadiddene."
        else:
            return f"Hello {lead_name}, this is Arjun from Enterprise Solutions. I am calling to follow up on our {deal_name} proposal for {company}."
