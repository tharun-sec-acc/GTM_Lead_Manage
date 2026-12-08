import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import hash_password
from app.compliance.models import CommunicationPreference
from app.database import Base, get_db
from app.main import app
from app.models import Contact, Lead, Suppression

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
    org = Organization(name="Compliance Shield Org", slug="comp-org", plan="enterprise")
    db_session.add(org)
    db_session.flush()

    user = User(
        email="dpo@complianceshield.com",
        hashed_password=hash_password("Pass12345!"),
        full_name="Chief Privacy Officer",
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
        company_name="GDPR Subject Corp",
        company_key="gdpr-subject",
        domain="gdpr-subject.com",
        email="subject@gdpr-subject.com",
    )
    db_session.add(lead)
    db_session.flush()

    contact = Contact(
        organization_id=org.id,
        lead_id=lead.id,
        name="Klaus Müller",
        email="subject@gdpr-subject.com",
        is_active=True,
    )
    db_session.add(contact)
    db_session.flush()

    pref = CommunicationPreference(
        organization_id=org.id,
        email="subject@gdpr-subject.com",
        token="valid-gdpr-privacy-token-12345",
        marketing_emails=True,
        sales_outreach=True,
    )
    db_session.add(pref)
    db_session.commit()

    return {"org_id": org.id, "email": user.email, "subject_email": "subject@gdpr-subject.com"}


def test_compliance_dsar_and_preference_center(client, auth_setup, db_session):
    # 1. Login as DPO
    login_res = client.post(
        "/auth/login",
        json={"email": auth_setup["email"], "password": "Pass12345!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    subject_email = auth_setup["subject_email"]

    # 2. DSAR Export Request
    export_res = client.post(
        "/compliance/dsar/export",
        headers=headers,
        json={"subject_email": subject_email, "reason": "Article 15 GDPR Data Portability"},
    )
    assert export_res.status_code == 201
    export_data = export_res.json()
    assert export_data["request_type"] == "export"
    assert export_data["status"] == "completed"
    assert len(export_data["export_data"]["contacts"]) == 1
    assert export_data["export_data"]["contacts"][0]["name"] == "Klaus Müller"

    # 3. DSAR Deletion Request (Right to be Forgotten)
    del_res = client.post(
        "/compliance/dsar/delete",
        headers=headers,
        json={"subject_email": subject_email, "reason": "Article 17 GDPR Right to be Forgotten"},
    )
    assert del_res.status_code == 201
    del_data = del_res.json()
    assert del_data["request_type"] == "delete"
    assert del_data["status"] == "completed"

    # Verify contact was anonymized
    c = db_session.query(Contact).filter(Contact.organization_id == auth_setup["org_id"]).first()
    assert c.name == "[GDPR Forgotten Subject]"
    assert "@privacy.deleted" in c.email

    # Verify suppression record was created
    supp = db_session.query(Suppression).filter(
        Suppression.email == subject_email,
    ).first()
    assert supp is not None
    assert supp.reason == "dsar_gdpr_deletion"

    # 4. List DSAR Audit Trail
    audit_res = client.get("/compliance/dsar/requests", headers=headers)
    assert audit_res.status_code == 200
    audit_list = audit_res.json()
    assert len(audit_list) >= 2

    # 5. Public Communication Preference Center (Without Auth - Token Based)
    pref_res = client.get("/privacy/preferences/valid-gdpr-privacy-token-12345")
    assert pref_res.status_code == 200
    pref_data = pref_res.json()
    assert pref_data["email"] == subject_email

    # 6. Public Preference Update (Unsubscribe from all)
    update_res = client.post(
        "/privacy/preferences/valid-gdpr-privacy-token-12345",
        json={"unsubscribed_all": True},
    )
    assert update_res.status_code == 200
    updated_pref = update_res.json()
    assert updated_pref["unsubscribed_all"] is True
    assert updated_pref["marketing_emails"] is False
    assert updated_pref["sales_outreach"] is False
