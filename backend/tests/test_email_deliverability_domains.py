import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import hash_password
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
    org_a = Organization(name="Deliverability Org", slug="deliv-org", plan="enterprise")
    db_session.add(org_a)
    db_session.flush()

    user_a = User(
        email="sender@deliv.com",
        hashed_password=hash_password("Pass12345!"),
        full_name="Sender Admin",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user_a)
    db_session.flush()

    member_a = OrganizationMember(organization_id=org_a.id, user_id=user_a.id, role="admin")
    db_session.add(member_a)
    db_session.commit()

    return {"org": org_a, "user": user_a}


def login(client, email):
    res = client.post("/auth/login", json={"email": email, "password": "Pass12345!"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_deliverability_domain_lifecycle_and_verification(client, auth_setup):
    headers = login(client, "sender@deliv.com")

    # 1. Add domain
    res = client.post("/deliverability/domains", json={"domain": "outreach.company.com"}, headers=headers)
    assert res.status_code == 201
    domain_data = res.json()
    assert domain_data["domain"] == "outreach.company.com"
    assert domain_data["status"] == "pending"
    assert "spf_value" in domain_data
    domain_id = domain_data["id"]

    # 2. List domains
    list_res = client.get("/deliverability/domains", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    # 3. Verify domain DNS
    verify_res = client.post(f"/deliverability/domains/{domain_id}/verify", headers=headers)
    assert verify_res.status_code == 200
    assert verify_res.json()["status"] == "verified"
    assert verify_res.json()["spf_verified"] is True
    assert verify_res.json()["dkim_verified"] is True

    # 4. Deliverability overview
    overview_res = client.get("/deliverability/overview", headers=headers)
    assert overview_res.status_code == 200
    assert overview_res.json()["reputation_score"] >= 99.0
    assert overview_res.json()["sending_health"] == "Optimal"
