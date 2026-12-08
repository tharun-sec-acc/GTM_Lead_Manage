"""Tests for Delivery Projects, Telephony Voice Calling & Analytics BI."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.crm.models import Opportunity
from app.database import Base, get_db
from app.main import app


@pytest.fixture
def proj_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'proj_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    with factory() as session:
        org = Organization(id="org-proj-a", name="Delivery Org A", slug="proj-a", plan="pro")
        user = User(
            id="user-proj-mgr",
            email="pm@delivery.com",
            hashed_password=hash_password("password123"),
            full_name="Delivery PM",
        )
        mem = OrganizationMember(organization_id=org.id, user_id=user.id, role="admin", status="active")
        from app.models import Lead
        from app.crm.models import Pipeline
        lead = Lead(id="lead-test-proj", company_name="Initech", company_key="initech")
        pipe = Pipeline(id="pipe-1", organization_id=org.id, name="Sales Pipeline")
        deal = Opportunity(
            id="deal-won-1",
            organization_id=org.id,
            pipeline_id=pipe.id,
            stage_id="stage-won-id",
            lead_id=lead.id,
            name="Initech - Growth Tier Deal",
            amount_cents=2500000,
            currency="USD",
            status="won",
        )
        session.add_all([org, user, mem, lead, pipe, deal])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


def auth_headers(token: str, org_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


def test_delivery_project_from_won_deal(proj_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-proj-mgr", "org-proj-a", "admin")
    headers = auth_headers(token, "org-proj-a")

    # 1. Convert Won Deal into Client Delivery Project
    res = client.post(
        "/projects/from-deal/deal-won-1",
        headers=headers,
    )
    assert res.status_code == 201
    project = res.json()
    assert project["name"].startswith("Delivery: Initech")
    assert project["budget"] == 25000.0
    assert len(project["milestones"]) == 3

    # 2. Add Deliverable Task
    res_task = client.post(
        f"/projects/{project['id']}/tasks",
        headers=headers,
        json={
            "title": "Configure production database replication",
            "priority": "high",
        },
    )
    assert res_task.status_code == 201
    task = res_task.json()
    assert task["status"] == "todo"

    # 3. Toggle Task
    res_toggle = client.post(
        f"/projects/tasks/{task['id']}/toggle",
        headers=headers,
    )
    assert res_toggle.status_code == 200
    assert res_toggle.json()["status"] == "done"


def test_telephony_voice_calling(proj_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-proj-mgr", "org-proj-a", "admin")
    headers = auth_headers(token, "org-proj-a")

    # 1. Initiate Softphone Outbound Call
    res_call = client.post(
        "/telephony/calls/dial",
        headers=headers,
        json={"to_number": "+1-555-0199"},
    )
    assert res_call.status_code == 201
    call = res_call.json()
    assert call["status"] == "in_progress"
    call_id = call["id"]

    # 2. Hangup Call with Duration & Automated Transcript/Sentiment
    res_hangup = client.post(
        f"/telephony/calls/{call_id}/hangup",
        headers=headers,
        json={
            "status": "completed",
            "duration_seconds": 142,
            "notes": "Discussed Q1 contract expansion.",
        },
    )
    assert res_hangup.status_code == 200
    ended_call = res_hangup.json()
    assert ended_call["status"] == "completed"
    assert ended_call["duration_seconds"] == 142
    assert ended_call["sentiment"] == "positive"
    assert ended_call["recording_url"] is not None
    assert "Prospect" in ended_call["transcript"]


def test_analytics_bi_overview(proj_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-proj-mgr", "org-proj-a", "admin")
    headers = auth_headers(token, "org-proj-a")

    res = client.get("/analytics/overview", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert "kpis" in data
    assert "sales_funnel" in data
    assert "health_distribution" in data
    assert data["kpis"]["won_revenue"] >= 25000.0
