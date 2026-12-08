"""Test Suite for Product-Aware GSTIN Radar & Multi-Tone Autonomous Outreach:
- Indian industrial cluster surveillance (Peenya, Chakan, Sriperumbudur, Manesar, Sanand)
- Automated product catalogue matching & ICP fit scoring
- Multi-tone copy generation (Executive, Consultative, Promotional, Vernacular Indic)
- Autonomous Lead creation & Activity timeline logging
- Multi-channel dispatch (Sarvam AI Voice Call, Meta WhatsApp, Email, All)
- Persistent auto-reach rule configuration & batch scanning
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.dependencies import TenantContext, get_tenant_context
from app.auth.models import Organization, OrganizationMember, User
from app.commerce.models import ProductCatalogItem
from app.config import settings
from app.crm.models import Activity
from app.database import Base, get_db
from app.main import app
from app.models import Lead, Product
from app.signals.models import GSTINRadarConfig


@pytest.fixture
def gstin_env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "allow_provider_simulation", True)
    db_file = tmp_path / "gstin_radar_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)

    with TestingSession() as session:
        org = Organization(id="org-gstin-1", name="Apex Logistics India", slug="apex-logistics")
        user = User(
            id="usr-gstin-1",
            email="founder@apexlogistics.in",
            hashed_password="hash",
            full_name="Apex Founder",
            is_active=True,
        )
        member = OrganizationMember(
            id="mem-gstin-1",
            organization_id=org.id,
            user_id=user.id,
            role="owner",
        )

        # Seed 2 products for the tenant
        prod1 = ProductCatalogItem(
            id="prod-telematics-01",
            organization_id=org.id,
            name="Denso AIS-140 Fleet Telematics",
            sku="DENSO-TEL-01",
            category="Hardware & IoT",
            description="Fleet tracking, AIS-140 compliance, GPS tracking and fuel sensors for commercial haulage.",
            unit_price=24999.0,
            currency="INR",
        )
        prod2 = ProductCatalogItem(
            id="prod-cpq-02",
            organization_id=org.id,
            name="RevOS Enterprise CPQ Suite",
            sku="REVOS-CPQ-02",
            category="Software",
            description="Automated quotes, GSTR billing, electronic signatures and Razorpay checkout for manufacturing.",
            unit_price=49999.0,
            currency="INR",
        )
        session.add_all([org, user, member, prod1, prod2])
        session.commit()

    def override_get_db():
        with TestingSession() as s:
            yield s

    def override_tenant():
        return TenantContext(
            user=user,
            organization=org,
            member=member,
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_tenant_context] = override_tenant
    client = TestClient(app)

    yield {
        "client": client,
        "session_factory": TestingSession,
        "org": org,
        "prod1": prod1,
        "prod2": prod2,
    }

    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_tenant_context, None)


def test_gstin_feed_product_matching_and_icp_fit(gstin_env):
    """Test retrieving newly registered GSTINs enriched with tenant product matching."""
    client = gstin_env["client"]

    res = client.get("/signals/gstin/feed?limit=6&tone=executive")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "simulation"
    assert data["detections_count"] >= 6
    assert data["active_tone"] == "executive"
    assert len(data["available_products"]) >= 2

    regs = data["registrations"]
    assert len(regs) >= 6

    # Verify first registration has complete details & product match
    first = regs[0]
    assert first["gstin"]
    assert len(first["gstin"]) == 15
    assert first["pan"] == first["gstin"][2:12]
    assert first["legal_name"]
    assert first["state"] in ["Karnataka", "Maharashtra", "Tamil Nadu", "Haryana", "Gujarat", "Telangana", "Uttar Pradesh"]
    assert first["hub_location"]
    assert first["key_director"]
    assert first["matched_product_name"] in ["Denso AIS-140 Fleet Telematics", "RevOS Enterprise CPQ Suite"]
    assert 85 <= first["icp_fit_score"] <= 100
    assert "preview_voice_script" in first
    assert "preview_whatsapp_message" in first


def test_gstin_outreach_preview_all_tones(gstin_env):
    """Test generating outreach previews across all 4 tones (Executive, Consultative, Promotional, Vernacular)."""
    client = gstin_env["client"]

    # 1. Executive Tone
    res_exec = client.get(
        "/signals/gstin/preview-outreach",
        params={
            "gstin": "29AABCU9603R1ZM",
            "company_name": "Apex Electrofleet Logistics",
            "director": "Vikram Rathore",
            "city": "Bengaluru",
            "hub": "Peenya Hub",
            "industry": "Automotive & Fleet",
            "tone": "executive",
            "product_name": "Denso AIS-140 Fleet Telematics",
            "language": "en-IN",
        },
    )
    assert res_exec.status_code == 200
    exec_data = res_exec.json()
    assert exec_data["tone"] == "executive"
    assert "Executive Briefing" in exec_data["whatsapp_message"]
    assert "institutional compliance" in exec_data["voice_script"].lower()
    assert "Strategic Enablement" in exec_data["email_subject"]

    # 2. Promotional Tone
    res_promo = client.get(
        "/signals/gstin/preview-outreach",
        params={
            "gstin": "27AAACB0343H1Z2",
            "company_name": "Shree Balaji Translink",
            "director": "Rajesh Sharma",
            "city": "Pune",
            "hub": "Chakan MIDC",
            "industry": "Logistics",
            "tone": "promotional",
            "product_name": "Denso AIS-140 Fleet Telematics",
            "language": "hi-IN",
        },
    )
    assert res_promo.status_code == 200
    promo_data = res_promo.json()
    assert promo_data["tone"] == "promotional"
    assert "60 Days Free" in promo_data["whatsapp_message"] or "Welcome Package" in promo_data["whatsapp_message"]
    assert "New Incorporation Subsidy" in promo_data["voice_script"]

    # 3. Technical Architecture Tone (5th Tone)
    res_tech = client.get(
        "/signals/gstin/preview-outreach",
        params={
            "gstin": "29AABCU9603R1ZM",
            "company_name": "Apex Electrofleet Logistics",
            "director": "Vikram Rathore",
            "city": "Bengaluru",
            "hub": "Peenya Hub",
            "industry": "Commercial EV Haulage",
            "tone": "technical",
            "product_name": "Denso AIS-140 Fleet Telematics",
            "language": "en-IN",
        },
    )
    assert res_tech.status_code == 200
    tech_data = res_tech.json()
    assert tech_data["tone"] == "technical"
    assert "CAN-bus" in tech_data["voice_script"] or "AIS-140" in tech_data["voice_script"]
    assert "Technical & Systems Architecture" in tech_data["whatsapp_message"]
    assert "REST API" in tech_data["whatsapp_message"]
    assert "Technical Architecture & System Specs" in tech_data["email_subject"]

    # 4. Regional State-Specific Vernacular Tones (Indic Dialects)
    # 4a. Tamil Nadu (State 33) -> Tamil (ta-IN)
    res_tn = client.get(
        "/signals/gstin/preview-outreach",
        params={
            "gstin": "33AAACT1234Q1ZA",
            "company_name": "Kavveri Precision Auto",
            "director": "Suresh Hegde",
            "city": "Chennai",
            "hub": "Sriperumbudur",
            "industry": "Manufacturing",
            "tone": "vernacular",
            "product_name": "RevOS Enterprise CPQ Suite",
        },
    )
    assert res_tn.status_code == 200
    tn_data = res_tn.json()
    assert tn_data["tone"] == "vernacular"
    assert tn_data["indic_language"] == "ta-IN"
    assert "வணக்கம்" in tn_data["voice_script"]
    assert "வாழ்த்துகள்" in tn_data["whatsapp_message"]

    # 4b. Karnataka (State 29) -> Kannada (kn-IN)
    res_ka = client.get(
        "/signals/gstin/preview-outreach",
        params={
            "gstin": "29AAACB1234S1ZC",
            "company_name": "Dynamic Autocorp",
            "director": "Harish Gowda",
            "city": "Bengaluru",
            "hub": "Peenya",
            "industry": "Manufacturing",
            "tone": "vernacular",
            "product_name": "Denso AIS-140 Fleet Telematics",
        },
    )
    assert res_ka.status_code == 200
    ka_data = res_ka.json()
    assert ka_data["indic_language"] == "kn-IN"
    assert "ನಮಸ್ಕಾರ" in ka_data["voice_script"]
    assert "ಶುಭಾಶಯಗಳು" in ka_data["whatsapp_message"]

    # 4c. Maharashtra (State 27) -> Marathi (mr-IN)
    res_mh = client.get(
        "/signals/gstin/preview-outreach",
        params={
            "gstin": "27AAACB0343H1Z2",
            "company_name": "Balaji Translink",
            "director": "Rajesh Sharma",
            "city": "Pune",
            "hub": "Chakan MIDC",
            "industry": "Logistics",
            "tone": "vernacular",
            "product_name": "Denso AIS-140 Fleet Telematics",
        },
    )
    assert res_mh.status_code == 200
    mh_data = res_mh.json()
    assert mh_data["indic_language"] == "mr-IN"
    assert "नमस्कार" in mh_data["voice_script"]
    assert "मनःपूर्वक शुभेच्छा" in mh_data["whatsapp_message"]

    # 4d. Gujarat (State 24) -> Gujarati (gu-IN)
    res_gj = client.get(
        "/signals/gstin/preview-outreach",
        params={
            "gstin": "24AAACW5678R1Z9",
            "company_name": "Western Corridor Express Cargo",
            "director": "Amit Patel",
            "city": "Ahmedabad",
            "hub": "Sanand GIDC",
            "industry": "Logistics",
            "tone": "vernacular",
            "product_name": "RevOS Enterprise CPQ Suite",
        },
    )
    assert res_gj.status_code == 200
    gj_data = res_gj.json()
    assert gj_data["indic_language"] == "gu-IN"
    assert "નમસ્તે" in gj_data["voice_script"]
    assert "શુભકામનાઓ" in gj_data["whatsapp_message"]

    # 4e. Telangana (State 36) -> Telugu (te-IN)
    res_ts = client.get(
        "/signals/gstin/preview-outreach",
        params={
            "gstin": "36AAACS9012D1Z4",
            "company_name": "Sai Krishna Agro Oils",
            "director": "Ramakrishna Rao",
            "city": "Hyderabad",
            "hub": "Patancheru",
            "industry": "Food Processing",
            "tone": "vernacular",
            "product_name": "RevOS Enterprise CPQ Suite",
        },
    )
    assert res_ts.status_code == 200
    ts_data = res_ts.json()
    assert ts_data["indic_language"] == "te-IN"
    assert "నమస్కారం" in ts_data["voice_script"]
    assert "శుభాకాంక్షలు" in ts_data["whatsapp_message"]

    # 4f. Haryana / North (State 06) -> Hindi (hi-IN)
    res_hr = client.get(
        "/signals/gstin/preview-outreach",
        params={
            "gstin": "06AAACD3456F1Z1",
            "company_name": "Deccan Cold Chain",
            "director": "Ananya Deshmukh",
            "city": "Gurugram",
            "hub": "Manesar",
            "industry": "Logistics",
            "tone": "vernacular",
            "product_name": "RevOS Enterprise CPQ Suite",
        },
    )
    assert res_hr.status_code == 200
    hr_data = res_hr.json()
    assert hr_data["indic_language"] == "hi-IN"
    assert "नमस्ते" in hr_data["voice_script"]
    assert "बधाइयाँ" in hr_data["whatsapp_message"]


def test_gstin_auto_reach_lead_and_activity_creation(gstin_env):
    """Test 1-Click Auto-Reach creating qualified Lead and logging Call/WhatsApp/Email activities."""
    client = gstin_env["client"]
    factory = gstin_env["session_factory"]

    gstin_sample = {
        "gstin": "29AAACB1234S1ZC",
        "legal_name": "Dynamic Autocorp Technologies Pvt Ltd",
        "trade_name": "Dynamic Autocorp",
        "pan": "AAACB1234S",
        "state": "Karnataka",
        "state_code": "29",
        "city": "Bengaluru",
        "hub_location": "Peenya & Electronic City Hub",
        "industry": "Automotive Manufacturing",
        "sub_sector": "Electric Vehicle Subsystems",
        "constitution": "Private Limited Company",
        "key_director": "Harish Gowda",
        "contact_email": "harish@dynamicautocorp.in",
        "contact_phone": "+91-9845112233",
        "indic_language": "kn-IN",
    }

    # Dispatch Auto-Reach with "all" channels and "consultative" tone
    res = client.post(
        "/signals/gstin/auto-reach",
        json={
            "gstin_data": gstin_sample,
            "channel": "all",
            "tone": "consultative",
        },
    )
    assert res.status_code == 200
    result = res.json()
    assert result["status"] == "simulation"
    assert result["company_name"] == "Dynamic Autocorp Technologies Pvt Ltd"
    assert result["tone"] == "consultative"
    assert result["channel"] == "all"
    assert "sarvam_voice" in result["dispatches"]
    assert "whatsapp" in result["dispatches"]
    assert "email" in result["dispatches"]
    assert {event["status"] for event in result["dispatches"].values()} == {"simulated"}

    lead_id = result["lead_id"]

    # Verify Database Lead Record
    with factory() as session:
        lead = session.scalar(select(Lead).where(Lead.id == lead_id))
        assert lead is not None
        assert lead.company_name == "Dynamic Autocorp Technologies Pvt Ltd"
        assert lead.key_person_info == "Harish Gowda"
        assert lead.extra["gstin"] == "29AAACB1234S1ZC"
        assert lead.extra["outreach_simulated"] is True
        assert lead.extra["outreach_tone"] == "consultative"

        # Verify CRM Activities logged on Lead timeline
        activities = session.scalars(select(Activity).where(Activity.lead_id == lead_id)).all()
        assert len(activities) >= 3  # Call, WhatsApp, Email activities

        call_act = next((a for a in activities if a.activity_type == "call"), None)
        assert call_act is not None
        assert "Sample voice call" in call_act.subject

        wa_act = next((a for a in activities if a.activity_type == "system"), None)
        assert wa_act is not None
        assert "Sample WhatsApp message" in wa_act.subject

        email_act = next((a for a in activities if a.activity_type == "email"), None)
        assert email_act is not None
        assert "Sample email" in email_act.subject


def test_gstin_auto_reach_technical_tone(gstin_env):
    """Test 1-Click Auto-Reach with Technical Architecture Tone."""
    client = gstin_env["client"]
    factory = gstin_env["session_factory"]

    gstin_sample = {
        "gstin": "29AABCU9603R1ZM",
        "legal_name": "Apex Electrofleet Logistics Pvt Ltd",
        "trade_name": "Apex Fleet",
        "pan": "AABCU9603R",
        "state": "Karnataka",
        "state_code": "29",
        "city": "Bengaluru",
        "hub_location": "Peenya Hub",
        "industry": "Commercial EV Haulage",
        "sub_sector": "Fleet Telematics & EV Charging",
        "constitution": "Private Limited Company",
        "key_director": "Vikram Rathore",
        "contact_email": "vikram@apexfleet.in",
        "contact_phone": "+91-9845998877",
        "indic_language": "en-IN",
    }

    res = client.post(
        "/signals/gstin/auto-reach",
        json={
            "gstin_data": gstin_sample,
            "channel": "all",
            "tone": "technical",
        },
    )
    assert res.status_code == 200
    result = res.json()
    assert result["status"] == "simulation"
    assert result["tone"] == "technical"
    lead_id = result["lead_id"]

    with factory() as session:
        lead = session.scalar(select(Lead).where(Lead.id == lead_id))
        assert lead is not None
        assert lead.extra["outreach_tone"] == "technical"

        activities = session.scalars(select(Activity).where(Activity.lead_id == lead_id)).all()
        wa_act = next((a for a in activities if a.activity_type == "system"), None)
        assert wa_act is not None
        assert "TECHNICAL" in wa_act.subject
        assert "CAN-bus" in wa_act.body or "AIS-140" in wa_act.body


def test_gstin_radar_config_and_automated_batch_scan(gstin_env):
    """Test updating auto-reach rules and executing an autonomous batch scan."""
    client = gstin_env["client"]
    factory = gstin_env["session_factory"]

    # 1. Get initial config
    res_cfg = client.get("/signals/gstin/config")
    assert res_cfg.status_code == 200
    cfg = res_cfg.json()
    assert "is_auto_reach_enabled" in cfg

    # 2. Update config to active with promotional tone and Karnataka/Maharashtra filters
    res_update = client.post(
        "/signals/gstin/config",
        json={
            "is_auto_reach_enabled": True,
            "default_tone": "promotional",
            "default_channel": "all",
            "target_states": ["Karnataka", "Maharashtra"],
            "min_fit_score": 85,
        },
    )
    assert res_update.status_code == 200
    updated = res_update.json()
    assert updated["is_auto_reach_enabled"] is True
    assert updated["default_tone"] == "promotional"
    assert updated["target_states"] == ["Karnataka", "Maharashtra"]

    # 3. Trigger manual batch scan with auto-reach enabled
    res_scan = client.post("/signals/gstin/scan")
    assert res_scan.status_code == 200
    scan_data = res_scan.json()
    assert scan_data["auto_reach_enabled"] is True
    assert scan_data["scanned_count"] >= 6
    assert scan_data["auto_reached_count"] >= 1
    assert scan_data["active_tone"] == "promotional"

    # Verify leads were created in database
    with factory() as session:
        leads = session.scalars(select(Lead).where(Lead.organization_id == "org-gstin-1")).all()
        assert len(leads) >= scan_data["auto_reached_count"]



def test_production_registry_has_no_sample_feed_or_outreach(gstin_env, monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    client = gstin_env["client"]
    response = client.get("/signals/gstin/feed")
    assert response.status_code == 200
    assert response.json()["status"] == "not_connected"
    assert response.json()["registrations"] == []
    assert client.get("/signals/gstin/config").status_code == 503
    assert client.post("/signals/gstin/scan").status_code == 503
    response = client.post("/signals/gstin/auto-reach", json={
        "gstin_data": {"legal_name": "Sample company"},
        "channel": "all",
    })
    assert response.status_code == 503
    with gstin_env["session_factory"]() as session:
        assert session.scalar(select(Lead)) is None
        assert session.scalar(select(Activity)) is None
