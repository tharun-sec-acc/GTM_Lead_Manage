"""Comprehensive test suite for OmniFlow Studio:
- Visual Custom Email Builder
- Meta WhatsApp Template Studio
- PulseFlow Conversational Bot OS & Interactive Simulation
- AI Co-Pilot Asset Generation
"""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.studio.models import WhatsAppTemplate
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


def test_whatsapp_template_lifecycle(studio_db, monkeypatch):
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

    settings_path = "/api/tenant-integrations/whatsapp"
    submit_path = f"/studio/whatsapp-templates/{template_id}/submit-meta"
    refresh_path = f"/studio/whatsapp-templates/{template_id}/refresh-meta"
    draft_path = f"/studio/whatsapp-templates/{template_id}"
    assert client.post(submit_path, headers=headers).status_code == 409

    # A historic simulated approval must show as a local draft.
    with studio_db() as session:
        cached = session.get(WhatsAppTemplate, template_id)
        cached.meta_template_id = "meta_waba_example_deadbeef"
        cached.meta_status = "approved"
        cached.quality_rating = "GREEN"
        session.commit()
    assert client.get(draft_path, headers=headers).json()["meta_status"] == "draft"
    assert client.get(draft_path, headers=headers).json()["meta_template_id"] is None

    credential_payload = {"secrets": {"waba_id": "123", "access_token": "workspace-token"}}
    save = client.post(settings_path, headers=headers, json={
        **credential_payload,
        "settings": {"telemetry": {"last_mode": "provider_verified"}},
    })
    assert save.status_code == 200
    assert save.json()["last_tested_at"] is None
    assert client.get(settings_path + "/telemetry", headers=headers).json()["status"] == "configured"
    assert client.post(submit_path, headers=headers).status_code == 422

    calls = []
    remote_templates = []
    def graph_request(method, url, **kwargs):
        assert url == f"https://graph.facebook.com/{settings.meta_graph_version}/123/message_templates"
        assert kwargs["headers"]["Authorization"] == "Bearer workspace-token"
        calls.append(method)
        if method == "GET":
            return httpx.Response(200, json={"data": remote_templates})
        payload = kwargs["json"]
        assert payload["language"] == "en_US"
        assert payload["components"][1]["example"]["body_text"] == [["Riya", "Acme"]]
        assert payload["components"][-1]["buttons"][1]["url"] == "https://revos.io/demo"
        remote_templates.append({
            "id": "5456", "name": payload["name"], "language": "en_US", "status": "PENDING",
        })
        return httpx.Response(200, json={"id": "5456", "status": "PENDING"})

    monkeypatch.setattr("app.conversations.providers.httpx.request", graph_request)
    assert client.post(settings_path + "/test", headers=headers).json()["verification_mode"] == "provider_verified"
    telemetry = client.get(settings_path + "/telemetry", headers=headers).json()
    assert telemetry["status"] == "verified"
    assert telemetry["last_tested_at"]
    examples = {"body_examples": ["Riya", "Acme"]}
    submitted = client.post(submit_path, headers=headers, json=examples)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["meta_status"] == "in_review"
    assert submitted.json()["quality_rating"] == "UNKNOWN"
    assert submitted.json()["meta_template_id"] == "5456"
    assert client.post(submit_path, headers=headers, json=examples).status_code == 200
    assert calls.count("POST") == 1
    assert client.put(draft_path, headers=headers, json={"body_text": "Changed text"}).status_code == 409

    remote_templates[0].update(status="APPROVED", quality_score={"score": "GREEN"})
    refreshed = client.post(refresh_path, headers=headers)
    assert refreshed.json()["meta_status"] == "approved"
    assert refreshed.json()["quality_rating"] == "GREEN"

    # A failed refresh preserves the last recorded provider status.
    def denied(*args, **kwargs):
        return httpx.Response(403, json={"error": {"message": "workspace-token"}})

    monkeypatch.setattr("app.conversations.providers.httpx.request", denied)
    denied_check = client.post(settings_path + "/test", headers=headers)
    assert denied_check.status_code == 502
    assert "workspace-token" not in denied_check.text
    assert client.get(settings_path + "/telemetry", headers=headers).json()["status"] == "configured"
    assert client.post(refresh_path, headers=headers).status_code == 502
    assert client.get(draft_path, headers=headers).json()["meta_status"] == "approved"
    assert client.post(settings_path, headers=headers, json={
        "secrets": {"access_token": "rotated-token"},
    }).status_code == 200
    assert client.get(settings_path + "/telemetry", headers=headers).json()["telemetry"]["test_count"] == 0

    def verify_rotation(method, url, **kwargs):
        assert method == "GET"
        assert url.endswith("/123/message_templates")
        assert kwargs["headers"]["Authorization"] == "Bearer rotated-token"
        return httpx.Response(200, json={"data": []})

    monkeypatch.setattr("app.conversations.providers.httpx.request", verify_rotation)
    assert client.post(settings_path + "/test", headers=headers).json()["verification_mode"] == "provider_verified"

    with studio_db() as session:
        user = User(id="studio-viewer", email="viewer@studio.example", hashed_password="unused", full_name="Viewer")
        session.add(user)
        session.flush()
        session.add(OrganizationMember(organization_id="org-studio-test", user_id=user.id, role="read_only", status="active"))
        session.commit()
    viewer_headers = get_auth_headers(user_id="studio-viewer")
    assert client.post(refresh_path, headers=viewer_headers).status_code == 403
    assert client.post(settings_path + "/test", headers=viewer_headers).status_code == 403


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


def test_pulseflow_debugger_validates_input_and_traces_branch(studio_db):
    client = TestClient(app)
    headers = get_auth_headers()
    nodes = [
        {"id": "ask", "type": "question", "title": "Email",
         "data": {"question": "Your email?", "input_type": "email", "save_to_field": "customer_email"},
         "next_node_id": "route"},
        {"id": "route", "type": "switch", "title": "Route", "next_node_id": "other",
         "data": {"field": "customer_email", "branches": [
             {"operator": "contains", "value": "@example.test", "next_node_id": "vip"},
         ]}},
        {"id": "other", "type": "message", "title": "General reply", "data": {"message": "Thanks."}},
        {"id": "vip", "type": "message", "title": "Account reply", "data": {"message": "We recorded {{customer_email}}."}},
    ]
    response = client.post("/studio/bots", headers=headers, json={
        "name": "Qualification", "trigger_keyword": "HELP", "nodes": nodes,
    })
    assert response.status_code == 201, response.text
    bot_id = response.json()["id"]
    path = f"/studio/bots/{bot_id}/simulate"

    def run(message, state=None, step=False):
        response = client.post(path, headers=headers, json={
            "message": message, "session_state": state, "single_step": step,
        })
        assert response.status_code == 200, response.text
        return response.json()

    first = run("HELP", step=True)
    assert first["outcome"] == "waiting_for_input"
    assert first["captured_lead_fields"] == {}
    retry = run("invalid", first["next_state"], True)
    assert retry["trace"][0]["outcome"] == "invalid_answer"
    accepted = run("buyer@example.test", retry["next_state"], True)
    assert accepted["outcome"] == "paused"
    assert accepted["captured_lead_fields"] == {"customer_email": "buyer@example.test"}
    branch = run("", accepted["next_state"], True)
    assert branch["trace"][0]["next_node_id"] == "vip"
    assert branch["trace"][0]["outcome"] == "branch_matched"
    result = run("", branch["next_state"], True)
    assert result["outcome"] == "completed"
    assert result["replies"][0]["text"] == "We recorded buyer@example.test."
    assert run("", result["next_state"])["replies"] == []

    # Stepping through a condition preserves the input used by a full turn.
    direct = [
        {"id": "start", "type": "trigger", "title": "Start", "data": {}, "next_node_id": "route"},
        {**nodes[1], "data": {"branches": [{"operator": "contains", "value": "help", "next_node_id": "other"}]}},
        *nodes[2:],
    ]
    assert client.put(f"/studio/bots/{bot_id}", headers=headers, json={"nodes": direct}).status_code == 200
    paused = run("HELP", step=True)
    assert run("", paused["next_state"], True)["trace"][0]["next_node_id"] == "other"
    assert run("HELP")["replies"][0]["text"] == "Thanks."

    cycle = [{"id": "connect", "type": "trigger", "title": "Cycle", "data": {}, "next_node_id": "connect"}]
    assert client.put(f"/studio/bots/{bot_id}", headers=headers, json={"nodes": cycle}).status_code == 200
    assert run("HELP")["outcome"] == "step_limit"
    assert client.put(f"/studio/bots/{bot_id}", headers=headers, json={
        "nodes": [{**cycle[0], "next_node_id": "unknown"}],
    }).status_code == 422


def test_email_qa_reports_invalid_saved_links(studio_db):
    client = TestClient(app)
    headers = get_auth_headers()
    response = client.post("/studio/email-templates", headers=headers, json={
        "name": "QA test", "subject": "Hello {{first-name}}",
        "html_content": '<a href="https://">Broken</a><a href="{{unsubscribe_url}}">Unsubscribe</a>',
    })
    assert response.status_code == 201
    template_id = response.json()["id"]
    qa = client.post(f"/studio/email-templates/{template_id}/qa-check", headers=headers).json()
    assert qa["invalid_links"] == ["https://"]
    assert qa["link_check_mode"] == "syntax_only"
    assert "Check the formatting of template variables." in qa["warnings"]
    assert "approximate" in qa["open_tracking_note"]
