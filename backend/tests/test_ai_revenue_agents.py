import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import hash_password
from app.database import Base, get_db
from app.main import app
from app.models import Contact, Lead

TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture
def db_session():
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_setup(db_session):
    org = Organization(name="Revenue AI Org", slug="rev-ai", plan="enterprise")
    db_session.add(org)
    db_session.flush()

    user = User(
        email="revlead@insightpilots.ai",
        hashed_password=hash_password("Pass12345!"),
        full_name="Rev AI Lead",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    db_session.flush()

    member = OrganizationMember(organization_id=org.id, user_id=user.id, role="admin")
    db_session.add(member)
    db_session.flush()

    lead = Lead(
        organization_id=org.id,
        company_name="Apex Logistics & Freight Corp",
        company_key="apex-logistics",
        domain="apex-logistics.com",
        industry="Logistics & Supply Chain",
        revenue="150 Cr",
        designation="VP of Fleet Ops",
        remarks="Expanding regional distribution hubs with 120 trucks.",
        qualification_status="pending",
    )
    db_session.add(lead)
    db_session.flush()

    contact1 = Contact(
        organization_id=org.id,
        lead_id=lead.id,
        name="Sunil Mehta",
        email="sunil@apex-logistics.com",
        title="VP Fleet Operations",
        is_key_decision_maker=True,
        is_active=True,
    )
    contact2 = Contact(
        organization_id=org.id,
        lead_id=lead.id,
        name="Anita Rao",
        email="anita@apex-logistics.com",
        title="Director of Transport IT",
        is_key_decision_maker=True,
        is_active=True,
    )
    db_session.add_all([contact1, contact2])
    db_session.commit()

    return {
        "org_id": org.id,
        "user_email": user.email,
        "lead_id": lead.id,
    }


def test_ai_revenue_agents_workflow(client, auth_setup):
    # 1. Log in to get JWT token
    login_res = client.post(
        "/auth/login",
        json={"email": auth_setup["user_email"], "password": "Pass12345!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    lead_id = auth_setup["lead_id"]

    # 2. Compute ICP fit score
    icp_res = client.post(f"/agents/icp-score/{lead_id}", headers=headers)
    assert icp_res.status_code == 200
    icp_data = icp_res.json()
    assert icp_data["firmographic_score"] == 35  # Logistics in primary ICP
    assert icp_data["total_score"] >= 75
    assert "Tier 1" in icp_data["fit_tier"]
    assert len(icp_data["reasons"]) >= 3

    # 3. Execute Research Agent Task
    exec_res = client.post(
        "/agents/execute",
        headers=headers,
        json={
            "agent_type": "research",
            "target_lead_id": lead_id,
            "parameters": {"depth": "deep"},
        },
    )
    assert exec_res.status_code == 201
    run_log = exec_res.json()
    assert run_log["agent_type"] == "research"
    assert run_log["status"] == "completed"
    assert "Apex Logistics & Freight Corp" in run_log["output_summary"]
    assert len(run_log["recommendations"]) >= 1

    # 4. Execute Personalization Agent Task
    pers_res = client.post(
        "/agents/execute",
        headers=headers,
        json={
            "agent_type": "personalization",
            "target_lead_id": lead_id,
            "parameters": {"value_proposition": "Yard Management Automation"},
        },
    )
    assert pers_res.status_code == 201
    pers_log = pers_res.json()
    assert pers_log["agent_type"] == "personalization"
    assert pers_log["confidence_score"] >= 0.85

    # 5. List Agent Execution Runs
    list_res = client.get("/agents/runs", headers=headers)
    assert list_res.status_code == 200
    runs = list_res.json()
    assert len(runs) >= 2
