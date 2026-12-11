from datetime import date, datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.dependencies import TenantContext, get_tenant_context
from app.auth.models import Organization, OrganizationMember, User
from app.database import Base, get_db
from app.main import app
from app.models import Contact, Lead
from app.crm.models import Opportunity, Pipeline, PipelineStage
from app.signals.service import create_signal, list_signals, action_signal, get_signal_stats
from app.signals.schemas import SignalCreate, SignalActionRequest
from app.deal_rooms.service import create_deal_room, list_deal_rooms, update_milestone, sign_deal_room, record_buyer_telemetry
from app.deal_rooms.schemas import DealRoomCreate, MilestoneUpdate, SignDealRoomRequest, TelemetryEvent
from app.renewals.service import create_renewal, list_renewals, update_renewal, generate_qbr_outline
from app.renewals.schemas import RenewalContractCreate, RenewalContractUpdate


@pytest.fixture
def test_env(tmp_path):
    db_file = tmp_path / "frontier_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)

    with TestingSession() as session:
        org = Organization(id="org-frontier-1", name="Apex Global Freight", slug="apex-freight")
        user = User(
            id="usr-frontier-1",
            email="cro@apexfreight.com",
            hashed_password="hash",
            full_name="Chief Revenue Officer",
            is_active=True,
        )
        member = OrganizationMember(
            id="mem-frontier-1",
            organization_id=org.id,
            user_id=user.id,
            role="admin",
        )
        lead = Lead(
            id="lead-frontier-1",
            organization_id=org.id,
            company_name="Tata Motors Commercial",
            company_key="tata-motors",
            domain="tatamotors.com",
            industry="Manufacturing",
            location="Pune, Maharashtra",
        )
        contact = Contact(
            id="cont-frontier-1",
            lead_id=lead.id,
            name="Vikram Sethi",
            title="VP Logistics",
            email="v.sethi@tatamotors.com",
        )
        pipe = Pipeline(
            id="pipe-1",
            organization_id=org.id,
            name="Standard Sales",
            is_default=True,
        )
        stage = PipelineStage(
            id="stg-1",
            pipeline_id=pipe.id,
            name="Proposal",
            position=1,
            probability=60,
        )
        opp = Opportunity(
            id="opp-1",
            organization_id=org.id,
            pipeline_id=pipe.id,
            stage_id=stage.id,
            lead_id=lead.id,
            name="Fleet Modernization Contract",
            amount_cents=5000000,
        )
        session.add_all([org, user, member, lead, contact, pipe, stage, opp])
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
        "org_id": org.id,
        "lead_id": lead.id,
        "opp_id": opp.id,
        "TestingSession": TestingSession,
    }

    app.dependency_overrides.clear()


def test_signal_evidence_creates_one_tenant_scoped_crm_task(test_env):
    client = test_env["client"]
    lead_id = test_env["lead_id"]
    payload = {
        "lead_id": lead_id,
        "signal_type": "leadership_change",
        "title": "New Chief Supply Chain Officer Appointed",
        "description": "New executive appointed to overhaul distribution.",
        "source_url": "https://example.com/news/leadership",
        "publisher": "Example publisher",
        "metadata_payload": {"followup_task_id": "forged-task"},
    }
    response = client.post("/signals", json=payload)
    assert response.status_code == 201
    signal = response.json()
    signal_id = signal["id"]
    assert signal["status"] == "new"
    assert signal["confidence_score"] == 0.0
    assert "followup_task_id" not in signal["metadata_payload"]
    assert client.post("/signals", json=payload).json()["id"] == signal_id
    assert client.post("/signals", json={**payload, "source_url": "javascript:alert(1)"}).status_code == 422

    with test_env["TestingSession"]() as session:
        org = Organization(id="other-org", name="Other workspace", slug="other-workspace")
        foreign_lead = Lead(
            id="foreign-lead",
            organization_id=org.id,
            company_name="Private account",
            company_key="private-account",
        )
        foreign_contact = Contact(id="foreign-contact", lead_id=foreign_lead.id, email="private@example.test")
        session.add_all([org, foreign_lead, foreign_contact])
        session.commit()
    assert client.post("/signals", json={**payload, "lead_id": foreign_lead.id}).status_code == 404
    assert client.post("/crm/tasks", json={
        "title": "Review contact", "lead_id": lead_id, "contact_id": foreign_contact.id,
    }).status_code == 404

    action_url = f"/signals/{signal_id}/action"
    assert client.post(action_url, json={"action_type": "resurrect_sequence"}).status_code == 501
    response = client.post(action_url, json={"action_type": "create_task", "notes": "Review next steps"})
    assert response.status_code == 200
    reviewed_signal = response.json()
    assert reviewed_signal["status"] == "actioned"
    task_id = reviewed_signal["metadata_payload"]["followup_task_id"]
    assert client.post(action_url, json={}).json()["metadata_payload"]["followup_task_id"] == task_id
    assert client.post(f"/signals/{signal_id}/dismiss").status_code == 409

    tasks = client.get("/crm/tasks", params={"lead_id": lead_id, "status": "open"})
    assert tasks.status_code == 200
    task, = tasks.json()
    assert task["id"] == task_id
    assert task["owner_id"] == "usr-frontier-1"
    assert payload["source_url"] in task["description"]
    assert "Review next steps" in task["description"]
    assert client.get("/crm/tasks", params={"task_id": task_id}).json() == [task]
    assert client.get("/crm/tasks", params={"task_id": "unavailable"}).json() == []
    stats = client.get("/signals/stats").json()
    assert stats["followup_tasks"] == 1
    assert stats["resurrected_deals"] == 0

    original_tenant = app.dependency_overrides[get_tenant_context]

    def other_tenant():
        user = original_tenant().user
        membership = OrganizationMember(organization_id=org.id, user_id=user.id, role="rep")
        return TenantContext(user=user, organization=org, member=membership)

    app.dependency_overrides[get_tenant_context] = other_tenant
    try:
        assert client.get("/crm/tasks", params={"task_id": task_id}).json() == []
        assert client.get("/signals").json() == []
        assert client.post(action_url, json={}).status_code == 404
    finally:
        app.dependency_overrides[get_tenant_context] = original_tenant


def test_autonomous_deal_rooms_and_map_milestones(test_env):
    client = test_env["client"]
    org_id = test_env["org_id"]
    lead_id = test_env["lead_id"]
    opp_id = test_env["opp_id"]

    # 1. Create Digital Sales Room
    payload = {
        "opportunity_id": opp_id,
        "lead_id": lead_id,
        "title": "Tata Motors — Enterprise RevOS Digital Sales Room",
        "target_go_live_date": str(date.today() + timedelta(days=25)),
        "contract_value_cents": 5000000,
        "currency": "INR",
        "welcome_message": "Welcome Tata Motors leadership to your dedicated sales room.",
    }
    res = client.post("/deal-rooms", json=payload)
    assert res.status_code == 201
    room = res.json()
    assert room["title"] == payload["title"]
    assert len(room["milestones"]) >= 5
    slug = room["slug"]
    milestone_id = room["milestones"][0]["id"]

    # 2. Update Milestone status
    patch_ms = client.patch(f"/deal-rooms/milestones/{milestone_id}", json={"is_completed": True})
    assert patch_ms.status_code == 200
    assert patch_ms.json()["is_completed"] is True

    # 3. Public buyer view & engagement telemetry
    pub_res = client.get(f"/public/deal-room/{slug}")
    assert pub_res.status_code == 200
    assert pub_res.json()["company_name"] == "Tata Motors Commercial"

    # Post telemetry: buyer spent 120 seconds on pricing
    tel_res = client.post(
        f"/public/deal-room/{slug}/track",
        json={"event_type": "pricing_view", "dwell_seconds": 120, "page_name": "pricing"},
    )
    assert tel_res.status_code == 204

    # Execute e-Signature
    sign_res = client.post(
        f"/public/deal-room/{slug}/sign",
        json={"signer_name": "Vikram Sethi", "signer_email": "v.sethi@tatamotors.com"},
    )
    assert sign_res.status_code == 200
    assert sign_res.json()["e_signature_status"] == "signed"


def test_renewals_pipeline_and_automated_qbr(test_env):
    client = test_env["client"]
    lead_id = test_env["lead_id"]

    # 1. Register renewal contract
    payload = {
        "lead_id": lead_id,
        "contract_name": "Tata Motors — Annual RevOS Platform",
        "annual_value_cents": 4800000,
        "currency": "INR",
        "start_date": str(date.today() - timedelta(days=300)),
        "renewal_date": str(date.today() + timedelta(days=65)),
        "renewal_stage": "60_days",
        "health_score": 92.0,
        "expansion_potential_cents": 1500000,
        "expansion_notes": "High satisfaction; procurement inquiring about 4 additional manufacturing plants.",
    }
    res = client.post("/renewals", json=payload)
    assert res.status_code == 201
    contract_id = res.json()["id"]

    # 2. List renewals
    list_res = client.get("/renewals")
    assert list_res.status_code == 200
    contracts = list_res.json()
    assert any(c["id"] == contract_id for c in contracts)

    # 3. Generate Automated Executive QBR Outline
    qbr_res = client.post(f"/renewals/{contract_id}/generate-qbr")
    assert qbr_res.status_code == 200
    qbr = qbr_res.json()
    assert "Tata Motors" in qbr["company_name"]
    assert len(qbr["value_delivered_highlights"]) >= 3
    assert len(qbr["recommended_expansion_tiers"]) >= 1


def test_predictive_revenue_forecast_and_deal_slippage(test_env):
    client = test_env["client"]
    res = client.get("/crm/forecast")
    assert res.status_code == 200
    data = res.json()
    assert "total_pipeline_formatted" in data
    assert "rep_weighted_commit_formatted" in data
    assert "ai_projected_commit_formatted" in data
    assert "single_threaded_risk_count" in data


def test_ask_insightpilots_revops_analyst_natural_language(test_env):
    client = test_env["client"]

    # 1. Ask account query
    res = client.post(
        "/analytics/ask-insightpilots",
        json={"prompt": "Show me all Manufacturing accounts in Maharashtra"},
    )
    assert res.status_code == 200
    ans = res.json()
    assert ans["query_type"] == "account_list"
    assert len(ans["data"]) >= 1

    # 2. Ask win rate drop diagnostic
    res_diag = client.post(
        "/analytics/ask-insightpilots",
        json={"prompt": "Why did our win rate drop in Enterprise deals this quarter?"},
    )
    assert res_diag.status_code == 200
    assert res_diag.json()["query_type"] == "diagnostic"

    # 3. Ask QBR outline
    res_qbr = client.post(
        "/analytics/ask-insightpilots",
        json={"prompt": "Draft a QBR deck outline for Tata Motors using support tickets"},
    )
    assert res_qbr.status_code == 200
    assert res_qbr.json()["query_type"] == "qbr_outline"
