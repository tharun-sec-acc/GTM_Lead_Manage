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
    org = Organization(name="Marketing Org", slug="mktg-org", plan="enterprise")
    db_session.add(org)
    db_session.flush()

    user = User(
        email="marketer@mktg.com",
        hashed_password=hash_password("Pass12345!"),
        full_name="Marketer Jane",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    db_session.flush()

    member = OrganizationMember(organization_id=org.id, user_id=user.id, role="admin")
    db_session.add(member)
    db_session.commit()

    return {"org": org, "user": user}


def login(client, email):
    res = client.post("/auth/login", json={"email": email, "password": "Pass12345!"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_ai_email_assist_generation(client, auth_setup):
    headers = login(client, "marketer@mktg.com")

    payload = {
        "objective": "Introduce TWMS to logistics heads",
        "audience_role": "VP of Supply Chain",
        "tone": "executive",
        "company_name": "Bharat Heavy Electricals",
        "product_name": "InsightPilots TWMS",
        "key_benefits": ["25% route savings", "100% automated POD"],
    }
    res = client.post("/templates/ai-assist", json=payload, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert len(data["subject_options"]) >= 3
    assert any("Bharat Heavy Electricals" in s for s in data["subject_options"])
    assert "25% route savings" in data["suggested_body"]
    assert len(data["cta_options"]) >= 2
    assert "executive" in data["rationale"].lower()


def test_visual_block_compiler(client):
    payload = {
        "title": "Welcome Email",
        "blocks": [
            {"type": "heading", "content": "Welcome to InsightPilots", "level": 1},
            {"type": "text", "content": "We are thrilled to have you onboard.\nStart your trial today."},
            {"type": "button", "content": "Open Dashboard", "url": "https://app.insightpilots.com/dashboard"},
            {"type": "divider"},
            {"type": "footer", "content": "InsightPilots Inc. 100 Enterprise Way."},
        ],
    }
    res = client.post("/templates/compile-blocks", json=payload)
    assert res.status_code == 200
    html = res.json()["compiled_html"]
    assert "<h1" in html
    assert "Welcome to InsightPilots" in html
    assert "Open Dashboard" in html
    assert "{{unsubscribe_url}}" in html
