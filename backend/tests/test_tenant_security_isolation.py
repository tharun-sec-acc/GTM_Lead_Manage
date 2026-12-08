"""Comprehensive Multi-Tenant Security & Cross-Organization Isolation Test Suite."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.commerce.models import Invoice, Quote
from app.crm.models import Opportunity, Pipeline, PipelineStage
from app.customers.models import SupportTicket
from app.database import Base, get_db
from app.main import app
from app.models import Batch, Contact, Lead
from app.projects.models import Project


@pytest.fixture
def sec_db(tmp_path):
    """Isolated SQLite database fixture with two multi-tenant organizations."""
    engine = create_engine(f"sqlite:///{tmp_path / 'sec_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    with factory() as session:
        # Organization Alpha
        org_alpha = Organization(id="org-alpha", name="Alpha Corp", slug="alpha", plan="enterprise")
        user_alpha = User(
            id="user-alpha",
            email="owner@alpha.com",
            hashed_password=hash_password("password123"),
            full_name="Alpha Owner",
        )
        mem_alpha = OrganizationMember(organization_id=org_alpha.id, user_id=user_alpha.id, role="owner", status="active")

        # Organization Beta
        org_beta = Organization(id="org-beta", name="Beta Corp", slug="beta", plan="pro")
        user_beta = User(
            id="user-beta",
            email="owner@beta.com",
            hashed_password=hash_password("password123"),
            full_name="Beta Owner",
        )
        mem_beta = OrganizationMember(organization_id=org_beta.id, user_id=user_beta.id, role="owner", status="active")

        # User Beta Rep (low privilege)
        user_beta_rep = User(
            id="user-beta-rep",
            email="rep@beta.com",
            hashed_password=hash_password("password123"),
            full_name="Beta Rep",
        )
        mem_beta_rep = OrganizationMember(organization_id=org_beta.id, user_id=user_beta_rep.id, role="rep", status="active")

        session.add_all([org_alpha, user_alpha, mem_alpha, org_beta, user_beta, mem_beta, user_beta_rep, mem_beta_rep])

        # Seed Alpha Resources
        alpha_lead = Lead(
            id="lead-alpha-1",
            organization_id=org_alpha.id,
            company_name="Alpha Secret Target Inc",
            domain="secretalpha.com",
            industry="Defense",
            company_key="secretalpha",
        )
        alpha_contact = Contact(
            id="contact-alpha-1",
            organization_id=org_alpha.id,
            lead_id=alpha_lead.id,
            name="Alice Alpha",
            email="alice@secretalpha.com",
        )
        alpha_pipeline = Pipeline(id="pipe-alpha", organization_id=org_alpha.id, name="Alpha Pipeline")
        session.add(alpha_pipeline)
        session.flush()

        alpha_stage = PipelineStage(id="stage-alpha", pipeline_id=alpha_pipeline.id, name="Alpha Discovery", position=1)
        session.add(alpha_stage)
        session.flush()

        alpha_deal = Opportunity(
            id="deal-alpha-1",
            organization_id=org_alpha.id,
            pipeline_id=alpha_pipeline.id,
            stage_id=alpha_stage.id,
            lead_id=alpha_lead.id,
            name="Alpha Million Dollar Deal",
            amount_cents=100_000_000,
        )
        alpha_quote = Quote(
            id="quote-alpha-1",
            organization_id=org_alpha.id,
            quote_number="QT-ALPHA-001",
            title="Alpha Confidential Quote",
            customer_name="Secret Client",
            customer_email="client@secretalpha.com",
            subtotal=500_000.0,
            total_amount=500_000.0,
        )
        alpha_invoice = Invoice(
            id="inv-alpha-1",
            organization_id=org_alpha.id,
            invoice_number="INV-ALPHA-001",
            customer_name="Secret Client",
            customer_email="client@secretalpha.com",
            total_amount=500_000.0,
        )
        alpha_ticket = SupportTicket(
            id="ticket-alpha-1",
            organization_id=org_alpha.id,
            ticket_number="TCK-ALPHA-001",
            contact_email="client@secretalpha.com",
            subject="Critical Vulnerability Report for Alpha",
            description="Alpha confidential ticket",
        )
        alpha_project = Project(
            id="proj-alpha-1",
            organization_id=org_alpha.id,
            name="Classified Alpha Implementation",
            client_name="Secret Client",
        )
        alpha_batch = Batch(
            id="batch-alpha-1",
            organization_id=org_alpha.id,
            filename="alpha_sensitive_leads.xlsx",
            content=b"dummy",
            headers=["Company", "Email"],
            status="completed",
        )

        session.add_all([
            alpha_lead, alpha_contact, alpha_deal, alpha_quote,
            alpha_invoice, alpha_ticket, alpha_project, alpha_batch,
        ])
        session.commit()

    client = TestClient(app)
    tokens = {
        "alpha_owner": create_access_token(user_alpha.id, org_alpha.id, "owner")[0],
        "beta_owner": create_access_token(user_beta.id, org_beta.id, "owner")[0],
        "beta_rep": create_access_token(user_beta_rep.id, org_beta.id, "rep")[0],
    }
    yield client, tokens, factory
    app.dependency_overrides.pop(get_db, None)


def test_cross_tenant_lead_isolation(sec_db):
    """Tenant Beta must not be able to read or query Tenant Alpha's leads."""
    client, tokens, _ = sec_db
    headers = {"Authorization": f"Bearer {tokens['beta_owner']}"}

    # Direct ID access
    res = client.get("/leads/lead-alpha-1", headers=headers)
    assert res.status_code in (404, 403), f"Expected 404/403, got {res.status_code}"

    # List query must not include Alpha leads
    res = client.get("/leads", headers=headers)
    if res.status_code == 200:
        raw = res.json()
        items = raw if isinstance(raw, list) else raw.get("items", [])
        lead_ids = [l["id"] for l in items if isinstance(l, dict) and "id" in l]
        assert "lead-alpha-1" not in lead_ids


def test_cross_tenant_deal_isolation(sec_db):
    """Tenant Beta must not be able to access Tenant Alpha's opportunities/deals."""
    client, tokens, _ = sec_db
    headers = {"Authorization": f"Bearer {tokens['beta_owner']}"}

    # Access Alpha deal
    res = client.get("/crm/deals/deal-alpha-1", headers=headers)
    assert res.status_code in (404, 403)

    # Deals list must be isolated
    res = client.get("/crm/deals", headers=headers)
    if res.status_code == 200:
        deal_ids = [d["id"] for d in res.json().get("items", [])]
        assert "deal-alpha-1" not in deal_ids


def test_cross_tenant_quote_and_invoice_isolation(sec_db):
    """Tenant Beta must not be able to read Tenant Alpha's quotes or invoices."""
    client, tokens, _ = sec_db
    headers = {"Authorization": f"Bearer {tokens['beta_owner']}"}

    # Quote
    res = client.get("/commerce/quotes/quote-alpha-1", headers=headers)
    assert res.status_code in (404, 403)

    # Invoice
    res = client.get("/commerce/invoices/inv-alpha-1", headers=headers)
    assert res.status_code in (404, 403)


def test_cross_tenant_support_ticket_isolation(sec_db):
    """Tenant Beta must not be able to access Tenant Alpha's support tickets."""
    client, tokens, _ = sec_db
    headers = {"Authorization": f"Bearer {tokens['beta_owner']}"}

    res = client.get("/customers/tickets/ticket-alpha-1", headers=headers)
    assert res.status_code in (404, 403)


def test_cross_tenant_project_isolation(sec_db):
    """Tenant Beta must not be able to access Tenant Alpha's projects."""
    client, tokens, _ = sec_db
    headers = {"Authorization": f"Bearer {tokens['beta_owner']}"}

    res = client.get("/projects/proj-alpha-1", headers=headers)
    assert res.status_code in (404, 403)


def test_cross_tenant_background_job_isolation(sec_db):
    """Tenant Beta must not be able to inspect or retry Tenant Alpha's background jobs."""
    client, tokens, _ = sec_db
    headers = {"Authorization": f"Bearer {tokens['beta_owner']}"}

    # Attempt to retry Alpha's batch job
    res = client.post("/admin/jobs/batch-alpha-1/retry", headers=headers)
    assert res.status_code in (404, 403)


def test_tenant_header_spoofing_resistance(sec_db):
    """
    Verification that passing an arbitrary X-Organization-Id header does NOT grant
    access to that tenant unless the user has an active membership in it.
    """
    client, tokens, _ = sec_db
    # Attacker has valid token for Beta, but supplies header for Alpha
    headers = {
        "Authorization": f"Bearer {tokens['beta_owner']}",
        "X-Organization-Id": "org-alpha",
    }

    # Attempt to access Alpha's lead using spoofed header
    res = client.get("/leads/lead-alpha-1", headers=headers)
    assert res.status_code in (404, 403), "Security violation: Header spoofing granted cross-tenant access!"

    # Search query with spoofed header must still only search user's authorized tenant
    res = client.get("/search?q=Secret", headers=headers)
    if res.status_code == 200:
        results = res.json().get("results", [])
        for r in results:
            assert r.get("id") != "lead-alpha-1"
            assert r.get("id") != "deal-alpha-1"


def test_rbac_admin_authorization(sec_db):
    """Low-privilege rep role must be denied access to admin health & telemetry."""
    client, tokens, _ = sec_db

    # Rep role -> 403 Forbidden
    rep_headers = {"Authorization": f"Bearer {tokens['beta_rep']}"}
    res = client.get("/admin/health", headers=rep_headers)
    assert res.status_code == 403

    # Owner role -> 200 OK
    owner_headers = {"Authorization": f"Bearer {tokens['beta_owner']}"}
    res = client.get("/admin/health", headers=owner_headers)
    assert res.status_code == 200
    assert res.json().get("status") in ("healthy", "degraded")


def test_outreach_messages_attachments_and_booking_are_workspace_scoped(sec_db, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "auth_allow_anonymous_fallback", False)
    client, tokens, _ = sec_db
    alpha = {"Authorization": f"Bearer {tokens['alpha_owner']}"}
    beta = {"Authorization": f"Bearer {tokens['beta_owner']}"}

    campaign = client.post("/campaigns", headers=alpha, json={"name": "Alpha outreach", "delays": []})
    assert campaign.status_code == 201
    campaign_path = f"/campaigns/{campaign.json()['id']}"
    enrollment = client.post(f"{campaign_path}/enrollments", headers=alpha, json={
        "lead_id": "lead-alpha-1", "recipient": "recipient@example.com",
    })
    assert enrollment.status_code == 201
    message = client.get(campaign_path, headers=alpha).json()["enrollments"][0]["messages"][0]
    message_path = f"/messages/{message['id']}"
    draft = {"subject": message["subject"], "body": message["body"]}
    assert client.post(f"{message_path}/approve", json=draft).status_code == 401
    assert client.post(f"{message_path}/approve", headers=beta, json=draft).status_code == 404
    assert client.get(f"{message_path}/attachments", headers=beta).status_code == 404
    assert client.get(f"{message_path}/attachments", headers=alpha).status_code == 200

    booking = client.post("/api/bookings/profiles", headers=alpha, json={"display_name": "Alpha calls"})
    assert booking.status_code == 201
    booking_path = f"/api/bookings/profiles/{booking.json()['id']}"
    assert client.get(booking_path, headers=alpha).status_code == 200
    assert client.get(booking_path, headers=beta).status_code == 404
    assert client.post(f"{booking_path}/deactivate", headers=beta).status_code == 404

    suppressed = client.post("/suppressions", headers=beta, json={
        "email": "recipient@example.com", "reason": "Workspace opt-out",
    })
    assert suppressed.status_code == 200
    assert client.post(f"{message_path}/approve", headers=alpha, json=draft).status_code == 200
    history = client.get("/mailbox/analytics", headers=beta).json()
    assert history["total_sent"] == 0


def test_workspace_lead_search_and_pagination(sec_db):
    client, tokens, factory = sec_db
    with factory.begin() as session:
        session.add_all([
            Lead(organization_id="org-alpha", company_key="alpha-fleet", company_name="Alpha Fleet", domain="alpha.example"),
            Lead(organization_id="org-beta", company_key="beta-fleet", company_name="Beta Fleet", domain="beta.example"),
        ])
    alpha = {"Authorization": f"Bearer {tokens['alpha_owner']}"}
    first = client.get("/leads?limit=1&include_totals=true", headers=alpha)
    assert first.headers["X-Has-More"] == "true"
    assert first.headers["X-Workspace-Companies"] == "2"
    second = client.get("/leads?limit=1&offset=1", headers=alpha)
    assert second.headers["X-Has-More"] == "false"
    assert first.json()[0]["id"] != second.json()[0]["id"]
    assert [lead["company_name"] for lead in client.get("/leads?search=Fleet", headers=alpha).json()] == ["Alpha Fleet"]
