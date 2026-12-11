"""Comprehensive test suite for Voice Calling, In-Browser WebCalling, and Sarvam AI Voice Agent integrations."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models import Lead


@pytest.fixture
def telephony_db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'telephony_test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)

    def override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    with factory() as session:
        org = Organization(
            id="org-telephony-test",
            name="RevOS Telephony Global Logistics",
            slug="telephony-global",
            plan="enterprise",
        )
        user = User(
            id="user-telephony-rep",
            email="rep@telephony.com",
            hashed_password=hash_password("password123"),
            full_name="Priya Sharma",
        )
        mem = OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role="admin",
            status="active",
        )
        lead1 = Lead(
            id="lead-tel-1",
            organization_id=org.id,
            company_name="VRL Logistics Limited",
            company_key="vrl-logistics-limited",
            key_person_info="Vijay Sankeshwar",
            location="Bengaluru, Karnataka",
            phone="+91-98450-11223",
            lifecycle_stage="lead",
        )
        lead2 = Lead(
            id="lead-tel-2",
            organization_id=org.id,
            company_name="Tata Advanced Fleet Systems",
            company_key="tata-advanced-fleet",
            key_person_info="Ratan Mistry",
            phone="+91-98450-44556",
            lifecycle_stage="qualified",
        )
        session.add_all([org, user, mem, lead1, lead2])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


def auth_headers(user_id="user-telephony-rep", org_id="org-telephony-test"):
    token, _, _ = create_access_token(user_id, org_id, "admin")
    return {
        "Authorization": f"Bearer {token}",
        "X-Organization-Id": org_id,
        "Content-Type": "application/json",
    }


def test_carrier_voice_calling_lifecycle(telephony_db):
    """Verifies outbound PSTN/carrier call dial, in-progress state, hangup, transcript, and sentiment."""
    client = TestClient(app)
    headers = auth_headers()

    # 1. Initiate Outbound Call
    dial_res = client.post(
        "/telephony/calls/dial",
        headers=headers,
        json={"to_number": "+91-98450-11223", "lead_id": "lead-tel-1"},
    )
    assert dial_res.status_code == 201
    call = dial_res.json()
    assert call["status"] == "logging"
    assert call["to_number"] == "+91-98450-11223"
    call_id = call["id"]

    # 2. Hangup Call with Duration & Disposition
    hangup_res = client.post(
        f"/telephony/calls/{call_id}/hangup",
        headers=headers,
        json={
            "status": "completed",
            "duration_seconds": 185,
            "disposition_code": "connected_interested",
            "notes": "Discussed 120-vehicle AIS-140 compliance migration.",
        },
    )
    assert hangup_res.status_code == 200
    ended = hangup_res.json()
    assert ended["status"] == "completed"
    assert ended["duration_seconds"] == 185
    assert ended["disposition_code"] == "connected_interested"
    assert ended["sentiment"] is None
    assert ended["recording_url"] is None
    assert ended["transcript"] is None


def test_webcalling_link_generation_and_session(telephony_db):
    """Verifies browser-to-browser WebCalling link generation, public session resolution, and honest preview status."""
    client = TestClient(app)
    headers = auth_headers()

    # 1. Create WebCall Link
    link_res = client.post(
        "/telephony/webcall/create-link",
        headers=headers,
        json={
            "lead_id": "lead-tel-1",
            "recipient_name": "Vijay Sankeshwar",
            "purpose": "Live Telematics Dashboard Walkthrough",
        },
    )
    assert link_res.status_code == 201
    link_data = link_res.json()
    assert "/call/" in link_data["webcall_url"]
    assert link_data["recipient_name"] == "Vijay Sankeshwar"
    call_id = link_data["call_id"]

    # 2. Public Client Resolves WebCall Session (no auth needed)
    sess_res = client.get(f"/telephony/webcall/{call_id}/session")
    assert sess_res.status_code == 200
    sess_data = sess_res.json()
    assert sess_data["recipient_name"] == "Vijay Sankeshwar"
    assert "RevOS Telephony Global Logistics" in sess_data["organization_name"]
    assert not sess_data["stun_turn_server"]
    assert not sess_data["audio_codec"]
    assert sess_data["status"] == "demo"

    # 3. Buyer Clicks 'Join Voice Call' in Browser
    conn_res = client.post(f"/telephony/webcall/{call_id}/connect")
    assert conn_res.status_code == 200
    conn_data = conn_res.json()
    assert conn_data["status"] == "demo"
    assert conn_data["audio_channel"] == "unavailable"


def test_sarvam_ai_agent_calling_and_multiturn_simulation(telephony_db):
    """Verifies Sarvam AI autonomous Indic voice agent outbound calling and multi-turn speech simulation."""
    client = TestClient(app)
    headers = auth_headers()

    # 1. Query Supported Indian Languages
    lang_res = client.get("/telephony/sarvam/languages")
    assert lang_res.status_code == 200
    lang_data = lang_res.json()
    assert len(lang_data["languages"]) >= 8
    hindi_lang = next(l for l in lang_data["languages"] if l["code"] == "hi-IN")
    assert hindi_lang["name"] == "Hindi (हिंदी)"

    # 2. Outbound Autonomous Voice Agent Call
    agent_res = client.post(
        "/telephony/sarvam/outbound-agent",
        headers=headers,
        json={
            "to_number": "+91-98450-11223",
            "lead_id": "lead-tel-1",
            "lead_name": "Vijay Sankeshwar",
            "company_name": "VRL Logistics",
            "language": "hi-IN",
            "agent_persona": "Priya (Senior Fleet Solutions Specialist)",
            "objective": "AIS-140 GPS Compliance",
        },
    )
    assert agent_res.status_code == 200
    agent_data = agent_res.json()
    assert agent_data["provider"] == "sarvam_ai"
    assert "Priya" in agent_data["system_instruction"]
    assert "Namaste" in agent_data["initial_greeting"]
    assert "call_record_id" in agent_data

    # 3. Multi-Turn Voice Simulation (Pricing Inquiry)
    turn_res = client.post(
        "/telephony/sarvam/simulate-turn",
        headers=headers,
        json={
            "call_id": agent_data["call_id"],
            "user_speech_transcript": "Aapka per vehicle pricing kitna hai?",
            "lead_name": "Vijay Sankeshwar",
            "company_name": "VRL Logistics",
            "language": "hi-IN",
        },
    )
    assert turn_res.status_code == 200
    turn_data = turn_res.json()
    assert "₹499" in turn_data["agent_response_text"]
    assert turn_data["detected_intent"] == "pricing_inquiry"
    assert turn_data["confidence_score"] >= 0.90


def test_batch_agent_campaign(telephony_db):
    """Verifies batch autonomous voice agent campaign across multiple CRM leads."""
    client = TestClient(app)
    headers = auth_headers()

    batch_res = client.post(
        "/telephony/agent/batch-campaign",
        headers=headers,
        json={
            "lead_ids": ["lead-tel-1", "lead-tel-2"],
            "language": "en-IN",
            "agent_persona": "Arjun (Enterprise Fleet Telematics Specialist)",
            "objective": "Automated Fleet Telematics Rollout",
        },
    )
    assert batch_res.status_code == 200
    batch_data = batch_res.json()
    assert batch_data["dispatched_count"] == 2
    assert batch_data["success_count"] == 2
    assert batch_data["failed_count"] == 0
    assert len(batch_data["call_records"]) == 2


def test_sarvam_lead_context_resolution(telephony_db):
    """Verifies Sarvam AI extracts Lead 360 context and auto-calibrates language (Kannada) by location."""
    client = TestClient(app)
    headers = auth_headers()

    ctx_res = client.get("/telephony/sarvam/lead-context/lead-tel-1", headers=headers)
    assert ctx_res.status_code == 200
    ctx = ctx_res.json()

    assert ctx["company_name"] == "VRL Logistics Limited"
    assert ctx["recommended_language"] == "kn-IN"
    assert "Kannada" in ctx["language_name"]
    assert "Namaskara" in ctx["opening_greeting"]
    assert "Priya" in ctx["recommended_persona"]


def test_sarvam_call_completion_and_crm_autosync(telephony_db):
    """Verifies that concluding a Sarvam voice call triggers multi-channel Central OS actions."""
    client = TestClient(app)
    headers = auth_headers()

    # Launch outbound call
    out_res = client.post(
        "/telephony/sarvam/outbound-agent",
        headers=headers,
        json={
            "to_number": "+91-98450-11223",
            "lead_id": "lead-tel-1",
            "lead_name": "Vijay Sankeshwar",
            "company_name": "VRL Logistics Limited",
            "language": "kn-IN",
            "agent_persona": "Priya (Senior Fleet Solutions Specialist)",
            "objective": "AIS-140 Compliance Demo",
        },
    )
    assert out_res.status_code == 200
    call_id = out_res.json()["call_id"]

    # Conclude call with meeting_requested
    comp_res = client.post(
        f"/telephony/sarvam/calls/{call_id}/complete",
        headers=headers,
        json={
            "lead_id": "lead-tel-1",
            "disposition_code": "meeting_requested",
            "duration_seconds": 128,
            "transcript_turns": [
                {"speaker": "agent", "text": "Namaskara Vijay avare! Nimmadhu VRL Logistics bagge mathadabahudha?"},
                {"speaker": "user", "text": "Haudu, naale madhyahna demo meeting itkoli."},
            ],
            "auto_send_whatsapp": True,
            "auto_schedule_crm": True,
        },
    )
    assert comp_res.status_code == 200
    comp_data = comp_res.json()

    assert comp_data["status"] == "completed"
    assert comp_data["sentiment"] == "positive"
    assert "actions_triggered" in comp_data
    assert len(comp_data["actions_triggered"]) >= 3

    # Verify Central OS automations took effect in database
    with telephony_db() as session:
        from app.models import Lead, Meeting
        from app.crm.models import Activity, CrmTask
        from app.conversations.models import Conversation, ConversationMessage

        # 1. Lead stage advanced to opportunity
        lead = session.get(Lead, "lead-tel-1")
        assert lead.lifecycle_stage == "opportunity"

        # 2. Activity logged
        acts = list(session.query(Activity).filter_by(lead_id="lead-tel-1").all())
        assert len(acts) >= 1
        assert "Sarvam AI Voice Call" in acts[0].subject

        # 3. Scheduled Briefing Meeting created
        mtgs = list(session.query(Meeting).filter_by(lead_id="lead-tel-1").all())
        assert len(mtgs) >= 1
        assert "Briefing" in mtgs[0].title

        # 4. Action Task created on CRM board
        tasks = list(session.query(CrmTask).filter_by(lead_id="lead-tel-1").all())
        assert len(tasks) >= 1
        assert tasks[0].priority == "high"

        # 5. WhatsApp Follow-up message queued
        conv = session.query(Conversation).filter_by(lead_id="lead-tel-1").first()
        assert conv is not None
        msgs = list(session.query(ConversationMessage).filter_by(conversation_id=conv.id).all())
        assert len(msgs) >= 1
        assert "deal-rooms" in msgs[0].body


def test_telephony_tenant_integrations_vault(telephony_db):
    """Verifies carrier and WebRTC providers in the BYO Integrations Vault."""
    client = TestClient(app)
    headers = auth_headers()

    # 1. List All Supported Providers
    list_res = client.get("/tenant-integrations", headers=headers)
    assert list_res.status_code == 200
    providers = {p["provider"]: p for p in list_res.json()}

    assert "sarvam_ai" in providers
    assert "twilio" in providers
    assert "exotel" in providers
    assert "plivo" in providers
    assert "webrtc" in providers

    # 2. Save and Test Twilio Credentials
    tw_save = client.post(
        "/tenant-integrations/twilio",
        headers=headers,
        json={
            "secrets": {
                "account_sid": "TEST_ACCOUNT_SID",
                "auth_token": "secret_twilio_token_12345",
                "phone_number": "+12025550199",
                "twiml_app_sid": "AP1234567890abcdef",
            },
        },
    )
    assert tw_save.status_code == 200

    tw_test = client.post("/tenant-integrations/twilio/test", headers=headers)
    assert tw_test.status_code == 200
    assert tw_test.json()["success"] is True
    assert tw_test.json()["verification_mode"] == "credential_validated"
    assert "No provider connection was tested" in tw_test.json()["message"]

    # 3. Save and Test Exotel India Credentials
    ex_save = client.post(
        "/tenant-integrations/exotel",
        headers=headers,
        json={
            "secrets": {
                "exotel_sid": "insightpilotsenterprises",
                "exotel_token": "secret_exotel_token_12345",
                "caller_id": "080-47192834",
            },
        },
    )
    assert ex_save.status_code == 200

    ex_test = client.post("/tenant-integrations/exotel/test", headers=headers)
    assert ex_test.status_code == 200
    assert ex_test.json()["success"] is True
    assert ex_test.json()["verification_mode"] == "credential_validated"
    assert "No provider connection was tested" in ex_test.json()["message"]
