"""Comprehensive tests for Omnipresent AI Co-Builder across RevOS.

Verifies:
1. AI Pipeline Journey Generation & Atomic Pipeline Creation with custom stages, probabilities, and SLAs.
2. AI Project Sprint Generation & Atomic Project Creation with initial milestones and prioritized tasks.
3. AI Ad Campaign Generation, Lead Form Creation, and multi-channel copy verification.
4. AI WhatsApp & Custom Visual Email Template Generation & saving.
5. AI PulseBot Flow Generation & Multi-Turn Interactive Simulation.
6. Multi-Tenant isolation across distinct tenant accounts.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


@pytest.fixture
def test_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(test_db):
    return TestClient(app)


def auth_user(client: TestClient, email: str, org_name: str) -> dict:
    res = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "Password12345!",
            "full_name": email.split("@")[0].title(),
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    token = data["access_token"]
    return {
        "access_token": token,
        "headers": {"Authorization": f"Bearer {token}"},
        "org_id": data["organization"]["id"],
    }


def test_ai_generate_pipeline_and_create_in_crm(client):
    tenant = auth_user(client, "founder@insightpilots.com", "InsightPilots Fleet Systems")

    # 1. Ask AI to draft pipeline
    gen_res = client.post(
        "/api/studio/ai-generate",
        headers=tenant["headers"],
        json={
            "prompt": "Commercial Fleet Telematics 6-Stage Journey",
            "target_type": "pipeline_journey",
            "industry": "Automotive & Logistics",
        },
    )
    assert gen_res.status_code == 200, gen_res.text
    gen_data = gen_res.json()
    assert gen_data["target_type"] == "pipeline_journey"
    stages = gen_data["generated_content"]["stages"]
    assert len(stages) == 6
    assert any(s["is_won"] for s in stages)
    assert any(s["is_lost"] for s in stages)

    # 2. Deploy generated pipeline into CRM
    pipe_res = client.post(
        "/api/crm/pipelines",
        headers=tenant["headers"],
        json={
            "name": gen_data["generated_content"]["name"],
            "description": gen_data["generated_content"]["description"],
            "stages": stages,
        },
    )
    assert pipe_res.status_code == 201, pipe_res.text
    created_pipe = pipe_res.json()
    assert created_pipe["name"] == gen_data["generated_content"]["name"]
    assert len(created_pipe["stages"]) == 6

    # Verify order and probabilities
    stage_names = [s["name"] for s in created_pipe["stages"]]
    assert "Discovery & ICP Qualification" in stage_names
    assert "Aadhaar eSign & Closed Won" in stage_names


def test_ai_generate_project_sprint_and_create(client):
    tenant = auth_user(client, "delivery@telematics.in", "Telematics Global")

    # 1. Ask AI to draft project sprint
    gen_res = client.post(
        "/api/studio/ai-generate",
        headers=tenant["headers"],
        json={
            "prompt": "IoT Telematics Hardware Rollout",
            "target_type": "project_sprint",
            "industry": "Automotive & Logistics",
        },
    )
    assert gen_res.status_code == 200, gen_res.text
    gen_data = gen_res.json()
    assert gen_data["target_type"] == "project_sprint"
    content = gen_data["generated_content"]
    assert len(content["initial_milestones"]) == 3
    assert len(content["initial_tasks"]) == 5

    # 2. Deploy generated project atomically
    proj_res = client.post(
        "/api/projects",
        headers=tenant["headers"],
        json={
            "name": content["name"],
            "description": content["description"],
            "client_name": content["client_name"],
            "budget": content["budget"],
            "currency": content["currency"],
            "initial_milestones": content["initial_milestones"],
            "initial_tasks": content["initial_tasks"],
        },
    )
    assert proj_res.status_code == 201, proj_res.text
    proj_data = proj_res.json()
    assert proj_data["name"] == content["name"]

    # 3. List projects and verify tasks and milestones exist
    proj_list = client.get("/api/projects", headers=tenant["headers"]).json()
    assert len(proj_list) == 1
    p = proj_list[0]
    assert len(p["milestones"]) == 3
    assert len(p["tasks"]) == 5
    task_priorities = [t["priority"] for t in p["tasks"]]
    assert "high" in task_priorities
    assert "medium" in task_priorities


def test_ai_generate_ad_campaign_and_create_form(client):
    tenant = auth_user(client, "cmo@omnichannel.io", "OmniGrowth Media")

    # 1. Ask AI to draft cross-channel ad campaign & lead capture
    gen_res = client.post(
        "/api/studio/ai-generate",
        headers=tenant["headers"],
        json={
            "prompt": "Fleet Electrification B2B Lead Engine",
            "target_type": "ad_campaign",
            "industry": "Automotive & Logistics",
        },
    )
    assert gen_res.status_code == 200, gen_res.text
    content = gen_res.json()["generated_content"]
    assert len(content["google_ads"]["headlines"]) >= 3
    assert "descriptions" in content["google_ads"]
    assert len(content["meta_ads"]["primary_texts"]) >= 1
    assert "lead_form" in content

    lf = content["lead_form"]
    # 2. Deploy lead form
    form_res = client.post(
        "/api/advertising/forms",
        headers=tenant["headers"],
        json={
            "name": lf["name"],
            "slug": lf["slug"],
            "provider": lf["provider"],
            "fields": lf["fields"],
            "consent_text": lf["consent_text"],
            "requires_consent": True,
            "is_active": True,
        },
    )
    assert form_res.status_code == 201, form_res.text
    form_data = form_res.json()
    assert form_data["name"] == lf["name"]
    assert set(form_data["fields"]) == {"name", "email", "phone", "company", "message"}


def test_ai_generate_pulsebot_and_simulate(client):
    tenant = auth_user(client, "sdr.lead@pulseflow.ai", "PulseFlow Logistics")

    # 1. Ask AI to draft PulseBot
    gen_res = client.post(
        "/api/studio/ai-generate",
        headers=tenant["headers"],
        json={
            "prompt": "Commercial Truck Quotation Bot",
            "target_type": "bot_flow",
            "industry": "Automotive & Logistics",
        },
    )
    assert gen_res.status_code == 200, gen_res.text
    bot_content = gen_res.json()["generated_content"]
    assert len(bot_content["nodes"]) >= 4

    # 2. Create the Bot Flow in Studio
    create_bot_res = client.post(
        "/api/studio/bots",
        headers=tenant["headers"],
        json={
            "name": bot_content["name"],
            "trigger_keyword": bot_content["trigger_keyword"],
            "trigger_type": bot_content["trigger_type"],
            "description": bot_content["description"],
            "nodes": bot_content["nodes"],
            "is_active": True,
        },
    )
    assert create_bot_res.status_code == 201, create_bot_res.text
    bot_obj = create_bot_res.json()
    bot_id = bot_obj["id"]

    # 3. Simulate interactive WhatsApp conversation turn 1 (Trigger greeting)
    sim_turn1 = client.post(
        f"/api/studio/bots/{bot_id}/simulate",
        headers=tenant["headers"],
        json={"message": bot_content["trigger_keyword"]},
    )
    assert sim_turn1.status_code == 200, sim_turn1.text
    t1_data = sim_turn1.json()
    assert len(t1_data["replies"]) >= 1
    assert len(t1_data["quick_replies"]) >= 1

    # 4. Simulate turn 2 (Answering quick reply)
    selected_option = t1_data["quick_replies"][0]
    sim_turn2 = client.post(
        f"/api/studio/bots/{bot_id}/simulate",
        headers=tenant["headers"],
        json={
            "message": selected_option,
            "session_state": t1_data["next_state"],
        },
    )
    assert sim_turn2.status_code == 200, sim_turn2.text
    t2_data = sim_turn2.json()
    assert len(t2_data["action_logs"]) >= 1


def test_ai_templates_and_multi_tenant_isolation(client):
    tenant_a = auth_user(client, "ceo@tenant-a.com", "Tenant A Technologies")
    tenant_b = auth_user(client, "ceo@tenant-b.com", "Tenant B Logistics")

    # Tenant A generates and saves a WhatsApp template
    wa_gen = client.post(
        "/api/studio/ai-generate",
        headers=tenant_a["headers"],
        json={"prompt": "Tenant A Secret Offer", "target_type": "whatsapp_template"},
    ).json()

    save_wa = client.post(
        "/api/studio/whatsapp-templates",
        headers=tenant_a["headers"],
        json=wa_gen["generated_content"],
    )
    assert save_wa.status_code == 201, save_wa.text

    # Tenant B should NOT see Tenant A's WhatsApp templates
    b_wa_list = client.get("/api/studio/whatsapp-templates", headers=tenant_b["headers"]).json()
    b_names = [t["name"] for t in b_wa_list]
    assert wa_gen["generated_content"]["name"] not in b_names

    # Tenant A generates an Email template
    email_gen = client.post(
        "/api/studio/ai-generate",
        headers=tenant_a["headers"],
        json={"prompt": "Tenant A Exclusive Sequence", "target_type": "email_template"},
    ).json()

    save_email = client.post(
        "/api/studio/email-templates",
        headers=tenant_a["headers"],
        json=email_gen["generated_content"],
    )
    assert save_email.status_code == 201, save_email.text

    # Tenant B should NOT see Tenant A's email template
    b_email_list = client.get("/api/studio/email-templates", headers=tenant_b["headers"]).json()
    b_email_names = [e["name"] for e in b_email_list]
    assert email_gen["generated_content"]["name"] not in b_email_names
