import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.dependencies import get_tenant_context, TenantContext
from app.auth.models import Organization, OrganizationMember, User
from app.database import Base, get_db
from app.main import app
from app.models import Lead, Contact


@pytest.fixture
def test_env(tmp_path):
    db_file = tmp_path / "connectors_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)

    with TestingSession() as session:
        org = Organization(id="org-conn-1", name="Apex Logistics Inc", slug="apex-logistics")
        user = User(
            id="usr-conn-1",
            email="ops@apex.com",
            hashed_password="hash",
            full_name="Operations Lead",
            is_active=True,
        )
        member = OrganizationMember(
            id="mem-conn-1",
            organization_id=org.id,
            user_id=user.id,
            role="admin",
        )
        session.add_all([org, user, member])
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
    yield client, TestingSession, "org-conn-1"
    app.dependency_overrides.clear()


def test_connector_crud_and_inbound_webhook(test_env):
    client, SessionLocal, org_id = test_env

    # 1. Create IndiaMART Connector
    create_resp = client.post(
        "/connectors",
        json={
            "name": "IndiaMART CNC RFQ Stream",
            "connector_type": "indiamart",
            "is_active": True,
            "credentials": {"api_key": "im_test_key_123"},
            "field_mappings": {
                "company_name": "SENDER_COMPANY",
                "contact_name": "SENDER_NAME",
                "email": "SENDER_EMAIL",
                "phone": "SENDER_MOBILE",
                "requirement": "QUERY_MESSAGE",
                "city": "SENDER_CITY",
            },
            "sync_schedule": "realtime",
        },
    )
    assert create_resp.status_code == 201
    conn_data = create_resp.json()
    assert conn_data["name"] == "IndiaMART CNC RFQ Stream"
    assert conn_data["connector_type"] == "indiamart"
    webhook_slug = conn_data["webhook_slug"]
    assert webhook_slug

    # 2. List connectors
    list_resp = client.get("/connectors")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) >= 1

    # 3. Ingest Inbound Lead via Webhook
    inbound_payload = {
        "SENDER_COMPANY": "Bharat Precision Engineering",
        "SENDER_NAME": "Rajesh Sharma",
        "SENDER_EMAIL": "rajesh@bharatprecision.in",
        "SENDER_MOBILE": "+919876543210",
        "QUERY_MESSAGE": "Urgent requirement for 5-axis CNC machining centers with delivery to Pune.",
        "SENDER_CITY": "Pune",
    }

    hook_resp = client.post(f"/connectors/webhook/{webhook_slug}", json=inbound_payload)
    assert hook_resp.status_code == 200
    hook_result = hook_resp.json()
    assert hook_result["success"] is True
    assert hook_result["is_duplicate"] is False
    lead_id = hook_result["lead_id"]
    assert lead_id

    # Verify Lead was created in DB with correct multi-tenant attributes
    with SessionLocal() as session:
        lead = session.get(Lead, lead_id)
        assert lead is not None
        assert lead.organization_id == org_id
        assert lead.company_name == "Bharat Precision Engineering"
        assert lead.email == "rajesh@bharatprecision.in"
        assert lead.phone == "+919876543210"
        assert lead.source == "indiamart"
        assert "Pune" in (lead.location or "")

        # Verify Contact created
        contact = session.query(Contact).filter(Contact.lead_id == lead.id).first()
        assert contact is not None
        assert contact.name == "Rajesh Sharma"

    # 4. Ingest Duplicate Lead (Same Email) -> Should update existing lead remarks
    dup_payload = {
        "SENDER_COMPANY": "Bharat Precision Engineering",
        "SENDER_NAME": "Rajesh Sharma",
        "SENDER_EMAIL": "rajesh@bharatprecision.in",
        "SENDER_MOBILE": "+919876543210",
        "QUERY_MESSAGE": "Followup: Need quotation with 18% GST breakdown.",
    }
    dup_resp = client.post(f"/connectors/webhook/{webhook_slug}", json=dup_payload)
    assert dup_resp.status_code == 200
    assert dup_resp.json()["is_duplicate"] is True
    assert dup_resp.json()["lead_id"] == lead_id

    # 5. WhatsApp Message Dispatch
    wa_resp = client.post(
        "/connectors/whatsapp/send",
        json={
            "recipient_phone": "+919876543210",
            "template_name": "lead_welcome",
            "parameters": ["Rajesh Sharma", "Bharat Precision Engineering"],
            "lead_id": lead_id,
        },
    )
    assert wa_resp.status_code == 200
    assert wa_resp.json()["status"] == "delivered"
