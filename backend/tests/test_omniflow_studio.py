"""Comprehensive test suite for OmniFlow Studio:
- Visual Custom Email Builder
- Meta WhatsApp Template Studio
- PulseFlow Conversational Bot OS & Interactive Simulation
- AI Co-Pilot Asset Generation
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password


@pytest.fixture
def studio_db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'studio_test.db'}",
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
            id="org-studio-test",
            name="RevOS Enterprise Studio Org",
            slug="revos-studio",
            plan="pro",
        )
        user = User(
            id="user-studio-admin",
            email="admin@revos-studio.com",
            hashed_password=hash_password("password123"),
            full_name="Studio Admin",
        )
        mem = OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role="admin",
            status="active",
        )
        session.add_all([org, user, mem])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


def get_auth_headers(user_id="user-studio-admin", org_id="org-studio-test"):
    token, _, _ = create_access_token(user_id, org_id, "admin")
    return {
        "Authorization": f"Bearer {token}",
        "X-Organization-Id": org_id,
        "Content-Type": "application/json",
    }


def test_whatsapp_template_lifecycle(studio_db):
    client = TestClient(app)
    headers = get_auth_headers()

    # 1. Create WhatsApp template
    create_payload = {
        "name": "enterprise_fleet_welcome_v1",
        "category": "MARKETING",
        "language": "en_US",
        "header_type": "TEXT",
        "header_content": "Exclusive Fleet Telematics Update",
        "body_text": "Hello {{1}}, welcome to RevOS Enterprise for {{2}}. We are ready to deploy your telematics.",
        "footer_text": "Reply STOP to unsubscribe",
        "buttons": [
            {"type": "QUICK_REPLY", "text": "Schedule 15m Demo"},
            {"type": "URL", "text": "View Portal", "url": "https://revos.io/demo"},
        ],
    }
    res = client.post("/studio/whatsapp-templates", headers=headers, json=create_payload)
    assert res.status_code == 201
    created = res.json()
    assert created["name"] == "enterprise_fleet_welcome_v1"
    assert created["meta_status"] == "draft"
    template_id = created["id"]

    # 2. List templates (should include the created template)
    res_list = client.get("/studio/whatsapp-templates", headers=headers)
    assert res_list.status_code == 200
    templates = res_list.json()
    assert any(t["id"] == template_id for t in templates)

    # 3. Update template
    res_update = client.put(
        f"/studio/whatsapp-templates/{template_id}",
        headers=headers,
        json={"body_text": "Updated: Hello {{1}} from {{2}}."},
    )
    assert res_update.status_code == 200
    assert res_update.json()["body_text"] == "Updated: Hello {{1}} from {{2}}."

    # 4. Submit to Meta for approval
    res_meta = client.post(f"/studio/whatsapp-templates/{template_id}/submit-meta", headers=headers)
    assert res_meta.status_code == 200
    meta_approved = res_meta.json()
    assert meta_approved["meta_status"] == "approved"
    assert meta_approved["quality_rating"] == "GREEN"
    assert meta_approved["meta_template_id"] is not None


def test_custom_email_builder_lifecycle(studio_db):
    client = TestClient(app)
    headers = get_auth_headers()

    # 1. Create custom visual email template with block hierarchy
    email_payload = {
        "name": "Q4 Commercial Fleet Proposal",
        "subject": "Exclusive Telematics Architecture for {{company_name}}",
        "preheader": "Grounded executive proposal for {{contact_name}}",
        "category": "outreach",
        "blocks": [
            {"id": "b1", "type": "header", "content": {"logo_text": "REVOS", "tagline": "Enterprise OS"}},
            {"id": "b2", "type": "hero", "content": {"headline": "Accelerate Conversions", "subheadline": "Built for {{company_name}}"}},
            {"id": "b3", "type": "text", "content": {"body": "Dear {{contact_name}},\n\nHere is your custom proposal."}},
            {"id": "b4", "type": "button", "content": {"button_text": "Review Proposal →", "url": "https://revos.io/deal-rooms", "color": "#4f46e5"}},
            {"id": "b5", "type": "signature", "content": {"name": "Tharun JS", "title": "Head of Enterprise", "company": "RevOS"}},
            {"id": "b6", "type": "footer", "content": {"disclaimer": "Unsubscribe anytime."}},
        ],
    }
    res = client.post("/studio/email-templates", headers=headers, json=email_payload)
    assert res.status_code == 201
    created = res.json()
    assert created["name"] == "Q4 Commercial Fleet Proposal"
    assert len(created["blocks"]) == 6
    template_id = created["id"]

    # 2. Get specific email template
    res_get = client.get(f"/studio/email-templates/{template_id}", headers=headers)
    assert res_get.status_code == 200
    assert res_get.json()["subject"] == "Exclusive Telematics Architecture for {{company_name}}"

    # 3. Update email template
    res_update = client.put(
        f"/studio/email-templates/{template_id}",
        headers=headers,
        json={"subject": "Updated Subject for {{company_name}}"},
    )
    assert res_update.status_code == 200
    assert res_update.json()["subject"] == "Updated Subject for {{company_name}}"


def test_pulseflow_conversational_bot_and_simulation(studio_db):
    client = TestClient(app)
    headers = get_auth_headers()

    # 1. Create a conversational bot flow
    bot_payload = {
        "name": "24/7 Fleet Lead Qualifier",
        "trigger_keyword": "FLEET",
        "trigger_type": "keyword",
        "description": "Qualifies commercial fleet inquiries and schedules demos.",
        "nodes": [
            {
                "id": "node_1",
                "type": "message",
                "title": "Welcome",
                "data": {"message": "Hello {{contact_name}}! Thanks for contacting RevOS Fleet."},
                "next_node_id": "node_2",
            },
            {
                "id": "node_2",
                "type": "question",
                "title": "Fleet Size Inquiry",
                "data": {
                    "question": "How many commercial vehicles do you operate?",
                    "options": ["1-10 Vehicles", "11-50 Vehicles", "50+ Vehicles"],
                    "save_to_field": "fleet_size",
                },
                "next_node_id": "node_3",
            },
            {
                "id": "node_3",
                "type": "booking",
                "title": "Schedule Briefing",
                "data": {"calendar_link": "http://localhost:3000/book/fleet-demo"},
                "next_node_id": "node_4",
            },
            {
                "id": "node_4",
                "type": "handoff",
                "title": "SDR Takeover",
                "data": {"message": "A senior logistics specialist has been notified."},
                "next_node_id": None,
            },
        ],
        "is_active": True,
    }
    res = client.post("/studio/bots", headers=headers, json=bot_payload)
    assert res.status_code == 201
    bot = res.json()
    assert bot["trigger_keyword"] == "FLEET"
    assert len(bot["nodes"]) == 4
    bot_id = bot["id"]

    # 2. Simulate Bot Turn 1: Trigger keyword "FLEET"
    sim_res1 = client.post(
        f"/studio/bots/{bot_id}/simulate",
        headers=headers,
        json={
            "message": "FLEET",
            "session_state": {},
            "contact_name": "Tharun JS",
            "company_name": "VRL Logistics",
        },
    )
    assert sim_res1.status_code == 200
    sim_data1 = sim_res1.json()
    assert len(sim_data1["replies"]) > 0
    # Should have triggered welcome and question with quick replies
    assert "fleet_size" in str(sim_data1) or len(sim_data1["quick_replies"]) > 0

    # 3. Simulate Bot Turn 2: User answers with fleet size option
    next_state = sim_data1["next_state"]
    sim_res2 = client.post(
        f"/studio/bots/{bot_id}/simulate",
        headers=headers,
        json={
            "message": "50+ Vehicles",
            "session_state": next_state,
            "contact_name": "Tharun JS",
            "company_name": "VRL Logistics",
        },
    )
    assert sim_res2.status_code == 200
    sim_data2 = sim_res2.json()
    assert sim_data2["captured_lead_fields"].get("fleet_size") == "50+ Vehicles"

    # 4. Toggle bot active status
    res_toggle = client.post(f"/studio/bots/{bot_id}/toggle", headers=headers)
    assert res_toggle.status_code == 200
    assert res_toggle.json()["is_active"] is False


def test_ai_copilot_generation(studio_db):
    client = TestClient(app)
    headers = get_auth_headers()

    # 1. Generate WhatsApp template via AI Co-Pilot
    res_wa = client.post(
        "/studio/ai/generate",
        headers=headers,
        json={
            "prompt": "Create an urgent welcome template for new GST registrants",
            "target_type": "whatsapp_template",
            "industry": "Commercial EV Manufacturing",
        },
    )
    assert res_wa.status_code == 200
    data_wa = res_wa.json()
    assert data_wa["target_type"] == "whatsapp_template"
    assert "body_text" in data_wa["generated_content"]

    # 2. Generate Email template via AI Co-Pilot
    res_em = client.post(
        "/studio/ai/generate",
        headers=headers,
        json={
            "prompt": "Draft an executive CPQ proposal email",
            "target_type": "email_template",
            "industry": "Logistics & Supply Chain",
        },
    )
    assert res_em.status_code == 200
    data_em = res_em.json()
    assert data_em["target_type"] == "email_template"
    assert len(data_em["generated_content"]["blocks"]) > 0

    # 3. Generate Bot flow via AI Co-Pilot
    res_bot = client.post(
        "/studio/ai/generate",
        headers=headers,
        json={
            "prompt": "Build an inbound quotation bot",
            "target_type": "bot_flow",
            "industry": "Automotive Engineering",
        },
    )
    assert res_bot.status_code == 200
    data_bot = res_bot.json()
    assert data_bot["target_type"] == "bot_flow"
    assert len(data_bot["generated_content"]["nodes"]) > 0
