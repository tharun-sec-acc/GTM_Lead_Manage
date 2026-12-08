"""Tests for Support Tickets, Customer Health, Onboarding & Customer Portal."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models import Lead


@pytest.fixture
def cust_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'cust_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    with factory() as session:
        org = Organization(id="org-cust-a", name="Support Org A", slug="cust-a", plan="pro")
        user = User(
            id="user-cust-agent",
            email="agent@support.com",
            hashed_password=hash_password("password123"),
            full_name="Support Agent",
        )
        mem = OrganizationMember(organization_id=org.id, user_id=user.id, role="admin", status="active")
        lead = Lead(id="lead-test-cust", company_name="Globex Inc", company_key="globex-inc", lifecycle_stage="customer")
        session.add_all([org, user, mem, lead])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


def auth_headers(token: str, org_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


def test_support_ticket_lifecycle(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-agent", "org-cust-a", "admin")
    headers = auth_headers(token, "org-cust-a")

    # 1. Create Ticket
    res = client.post(
        "/customers/tickets",
        headers=headers,
        json={
            "contact_email": "ops@globex.com",
            "subject": "Integration Webhook Latency",
            "description": "We are noticing a 2-second delay in event delivery.",
            "category": "technical",
            "priority": "high",
        },
    )
    assert res.status_code == 201
    ticket = res.json()
    assert ticket["ticket_number"].startswith("TCK-")
    assert ticket["status"] == "open"
    assert ticket["priority"] == "high"
    assert len(ticket["messages"]) == 1

    # 2. Add Agent Reply
    res_msg = client.post(
        f"/customers/tickets/{ticket['id']}/messages",
        headers=headers,
        json={"body": "We have scaled up the webhook worker pool. Please verify now.", "is_internal": False},
    )
    assert res_msg.status_code == 200
    assert res_msg.json()["body"].startswith("We have scaled up")

    # 3. Resolve Ticket with CSAT
    res_res = client.post(
        f"/customers/tickets/{ticket['id']}/resolve?csat_score=5",
        headers=headers,
    )
    assert res_res.status_code == 200
    resolved = res_res.json()
    assert resolved["status"] == "resolved"
    assert resolved["csat_score"] == 5


def test_customer_health_and_onboarding(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-agent", "org-cust-a", "admin")
    headers = auth_headers(token, "org-cust-a")

    # 1. Upsert Health Record
    res_h = client.post(
        "/customers/health",
        headers=headers,
        json={
            "lead_id": "lead-test-cust",
            "health_score": 94,
            "health_status": "healthy",
            "churn_risk_score": 6,
            "onboarding_pct": 80,
            "nps_score": 50,
            "notes": "Key champion highly satisfied with automated pipeline sync.",
        },
    )
    assert res_h.status_code == 200
    assert res_h.json()["health_score"] == 94

    # 2. Add Onboarding Task
    res_task = client.post(
        "/customers/onboarding",
        headers=headers,
        json={
            "lead_id": "lead-test-cust",
            "title": "Configure SSO & Microsoft 365 OAuth",
            "sequence_order": 1,
        },
    )
    assert res_task.status_code == 201
    task = res_task.json()
    assert task["status"] == "pending"

    # 3. Toggle Onboarding Task
    res_toggle = client.post(
        f"/customers/onboarding/{task['id']}/toggle",
        headers=headers,
    )
    assert res_toggle.status_code == 200
    assert res_toggle.json()["status"] == "completed"


def test_customer_portal_session(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-agent", "org-cust-a", "admin")
    headers = auth_headers(token, "org-cust-a")

    # 1. Generate Portal Token
    res = client.post(
        "/customers/portal-sessions",
        headers=headers,
        json={
            "lead_id": "lead-test-cust",
            "customer_email": "ops@globex.com",
        },
    )
    assert res.status_code == 201
    portal = res.json()
    access_token = portal["access_token"]

    # 2. Access Public Portal View
    res_view = client.get(f"/customers/portal/{access_token}")
    assert res_view.status_code == 200
    view_data = res_view.json()
    assert view_data["customer_email"] == "ops@globex.com"
    assert "tickets" in view_data
    assert "onboarding" in view_data


def test_support_desk_advanced_search_and_stats(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-agent", "org-cust-a", "admin")
    headers = auth_headers(token, "org-cust-a")

    # 1. Create multiple tickets with different priorities and categories
    res1 = client.post(
        "/customers/tickets",
        headers=headers,
        json={
            "contact_name": "Alice Corp",
            "contact_email": "alice@corp.com",
            "contact_phone": "+919876543210",
            "subject": "Sarvam Voice Latency in Kannada",
            "description": "Call streaming delay observed on outbound pipeline.",
            "category": "technical",
            "priority": "urgent",
            "product_affected": "Sarvam Voice Calling",
        },
    )
    assert res1.status_code == 201
    t1 = res1.json()
    assert t1["contact_name"] == "Alice Corp"
    assert t1["product_affected"] == "Sarvam Voice Calling"

    res2 = client.post(
        "/customers/tickets",
        headers=headers,
        json={
            "contact_name": "Bob Merchant",
            "contact_email": "bob@merchant.com",
            "subject": "GST Invoice Tax Rounding Query",
            "description": "Line item rounding issue on CGST calculation.",
            "category": "billing",
            "priority": "medium",
            "product_affected": "Invoicing & GSTIN",
        },
    )
    assert res2.status_code == 201

    # 2. Check stats endpoint
    res_stats = client.get("/customers/tickets/stats", headers=headers)
    assert res_stats.status_code == 200
    stats = res_stats.json()
    assert stats["total_tickets"] >= 2
    assert stats["urgent_tickets"] >= 1
    assert "sla_compliance_pct" in stats

    # 3. Search and filter tickets
    res_search = client.get("/customers/tickets?query=Kannada", headers=headers)
    assert res_search.status_code == 200
    results = res_search.json()
    assert len(results) == 1
    assert results[0]["id"] == t1["id"]

    # 4. Filter by priority
    res_urgent = client.get("/customers/tickets?priority=urgent", headers=headers)
    assert res_urgent.status_code == 200
    assert all(t["priority"] == "urgent" for t in res_urgent.json())

    # 5. Fetch single ticket details
    res_details = client.get(f"/customers/tickets/{t1['id']}", headers=headers)
    assert res_details.status_code == 200
    assert res_details.json()["id"] == t1["id"]
    assert len(res_details.json()["messages"]) >= 1

    # 6. Update ticket status with note
    res_status = client.post(
        f"/customers/tickets/{t1['id']}/status",
        headers=headers,
        json={"status": "in_progress", "note": "Assigned to VoIP engineering team."},
    )
    assert res_status.status_code == 200
    assert res_status.json()["status"] == "in_progress"


def test_public_client_portal_flow(cust_db):
    client = TestClient(app)

    # 1. Public Ticket Submission (no auth header needed)
    res_pub = client.post(
        "/customers/tickets/public/submit",
        json={
            "contact_name": "External Client",
            "contact_email": "client@external.com",
            "contact_phone": "+14155552671",
            "subject": "Need help with WhatsApp Webhook Callback",
            "description": "Incoming WhatsApp replies are not updating lead status.",
            "category": "technical",
            "priority": "high",
            "product_affected": "Omnichannel WhatsApp",
        },
    )
    assert res_pub.status_code == 201
    pub_ticket = res_pub.json()
    ticket_num = pub_ticket["ticket_number"]
    assert ticket_num.startswith("TCK-")

    # 2. Public Tracking
    res_track = client.get(f"/customers/tickets/public/track?ticket_number={ticket_num}")
    assert res_track.status_code == 200
    track_data = res_track.json()
    assert track_data["ticket"]["ticket_number"] == ticket_num
    assert track_data["sla_status"] in ["on_track", "breached"]

    # 3. Public Customer Reply
    res_reply = client.post(
        f"/customers/tickets/public/{ticket_num}/reply",
        json={"body": "Here are the curl logs showing HTTP 403 on callback URL.", "is_internal": False},
    )
    assert res_reply.status_code == 200
    assert res_reply.json()["sender_type"] == "customer"

    # 4. Public CSAT Survey Submission
    res_csat = client.post(
        "/customers/tickets/public/csat",
        json={
            "ticket_number": ticket_num,
            "score": 5,
            "feedback": "Resolution was instant and technical team was outstanding!",
        },
    )
    assert res_csat.status_code == 200
    assert res_csat.json()["csat_score"] == 5
