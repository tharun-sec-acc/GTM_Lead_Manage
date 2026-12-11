import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import hash_password
from app.crm.models import Opportunity
from app.database import Base, get_db
from app.main import app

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
    org = Organization(name="Attribution Org", slug="attr-org", plan="enterprise")
    db_session.add(org)
    db_session.flush()

    user = User(
        email="revops@insightpilots.ai",
        hashed_password=hash_password("Pass12345!"),
        full_name="RevOps Manager",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    db_session.flush()

    member = OrganizationMember(organization_id=org.id, user_id=user.id, role="admin")
    db_session.add(member)
    db_session.flush()

    from app.crm.models import Pipeline, PipelineStage
    from app.models import Lead

    pipe = Pipeline(organization_id=org.id, name="Sales Pipeline", is_default=True)
    db_session.add(pipe)
    db_session.flush()

    stage = PipelineStage(pipeline_id=pipe.id, name="Closed Won", position=1, is_won=True, probability=100)
    db_session.add(stage)
    db_session.flush()

    lead = Lead(
        organization_id=org.id,
        company_name="Fleet Systems Ltd",
        company_key="fleet-systems",
        domain="fleet-systems.com",
    )
    db_session.add(lead)
    db_session.flush()

    # Add won opportunities
    opp1 = Opportunity(
        organization_id=org.id,
        pipeline_id=pipe.id,
        stage_id=stage.id,
        lead_id=lead.id,
        name="Enterprise Fleet Telematics Contract",
        amount_cents=6000000,
        status="won",
    )
    opp2 = Opportunity(
        organization_id=org.id,
        pipeline_id=pipe.id,
        stage_id=stage.id,
        lead_id=lead.id,
        name="Midmarket Yard Automation Pilot",
        amount_cents=4000000,
        status="won",
    )
    db_session.add_all([opp1, opp2])
    db_session.commit()

    return {"org_id": org.id, "email": user.email}


def test_multi_touch_revenue_attribution_models(client, auth_setup):
    # 1. Login
    login_res = client.post(
        "/auth/login",
        json={"email": auth_setup["email"], "password": "Pass12345!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. First-Touch Attribution
    first_res = client.get("/analytics/attribution?model=first_touch", headers=headers)
    assert first_res.status_code == 200
    first_data = first_res.json()
    assert first_data["model"] == "first_touch"
    assert first_data["total_revenue"] == 100000.0
    bedrock_ch = next(c for c in first_data["channels"] if c["channel"] == "Bedrock AI Outreach")
    assert bedrock_ch["attributed_revenue"] == 55000.0
    assert bedrock_ch["percentage"] == 55.0

    # 3. Position-Based (U-shaped 40-20-40) Attribution
    u_res = client.get("/analytics/attribution?model=position_based", headers=headers)
    assert u_res.status_code == 200
    u_data = u_res.json()
    assert u_data["model"] == "position_based"
    inbound_ch = next(c for c in u_data["channels"] if c["channel"] == "Inbound Web & Ads")
    assert inbound_ch["attributed_revenue"] == 40000.0

    # 4. Linear Attribution (25% equal)
    lin_res = client.get("/analytics/attribution?model=linear", headers=headers)
    assert lin_res.status_code == 200
    lin_data = lin_res.json()
    assert lin_data["model"] == "linear"
    for ch in lin_data["channels"]:
        assert ch["attributed_revenue"] == 25000.0
        assert ch["percentage"] == 25.0
