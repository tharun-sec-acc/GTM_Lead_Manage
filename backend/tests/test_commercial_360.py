import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.dependencies import get_tenant_context, TenantContext
from app.auth.models import Organization, OrganizationMember, User
from app.commerce.models import Invoice, Quote
from app.crm.models import Opportunity, Pipeline, PipelineStage
from app.customers.models import CustomerHealthRecord, SupportTicket
from app.database import Base, get_db
from app.main import app
from app.models import Contact, Lead


@pytest.fixture
def comm_360_env(tmp_path):
    db_file = tmp_path / "comm_360_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)

    with TestingSession() as session:
        org = Organization(id="org-c360-1", name="Zyrotek Global", slug="zyrotek")
        user = User(
            id="usr-c360-1",
            email="leader@zyrotek.com",
            hashed_password="hash",
            full_name="RevOps Leader",
            is_active=True,
        )
        member = OrganizationMember(
            id="mem-c360-1",
            organization_id=org.id,
            user_id=user.id,
            role="admin",
        )
        lead = Lead(
            id="lead-c360-1",
            organization_id=org.id,
            company_name="Apex Aerospace Industries",
            company_key="apex-aerospace",
            domain="apexaero.com",
            industry="Aerospace & Defense",
            email="contracts@apexaero.com",
            phone="+918012345678",
            lifecycle_stage="customer",
            score=95,
        )
        contact = Contact(
            id="cnt-c360-1",
            organization_id=org.id,
            lead_id=lead.id,
            name="Vikram Seth",
            title="Chief Procurement Officer",
            email="vikram@apexaero.com",
            is_key_decision_maker=True,
        )
        pipeline = Pipeline(id="pip-1", organization_id=org.id, name="Enterprise Pipeline")
        stage = PipelineStage(id="stg-won", pipeline_id=pipeline.id, name="Closed Won", is_won=True)
        deal = Opportunity(
            id="opp-1",
            organization_id=org.id,
            pipeline_id=pipeline.id,
            stage_id=stage.id,
            lead_id=lead.id,
            name="Apex Avionics Suite Contract",
            amount_cents=125000000,
            currency="INR",
            status="won",
        )
        quote = Quote(
            id="q-1",
            organization_id=org.id,
            quote_number="QT-2026-001",
            title="Avionics Telemetry Integration Quote",
            lead_id=lead.id,
            customer_name="Apex Aerospace",
            customer_email="contracts@apexaero.com",
            subtotal=1000000.0,
            tax_amount=180000.0,
            total_amount=1180000.0,
            currency="INR",
            status="accepted",
        )
        invoice = Invoice(
            id="inv-1",
            organization_id=org.id,
            invoice_number="INV-2026-001",
            customer_name="Apex Aerospace",
            customer_email="contracts@apexaero.com",
            amount=1000000.0,
            tax_amount=180000.0,
            total_amount=1180000.0,
            currency="INR",
            status="paid",
        )
        ticket = SupportTicket(
            id="tck-1",
            organization_id=org.id,
            ticket_number="TCK-1002",
            lead_id=lead.id,
            contact_email="vikram@apexaero.com",
            subject="Telemetry API Rate Limit Configuration",
            description="Requesting increase in burst queries.",
            category="api",
            priority="medium",
            status="resolved",
        )
        health = CustomerHealthRecord(
            id="hlth-1",
            organization_id=org.id,
            lead_id=lead.id,
            health_score=94,
            health_status="healthy",
            churn_risk_score=6,
            onboarding_pct=100,
            nps_score=90,
        )
        session.add_all([org, user, member, lead, contact, pipeline, stage, deal, quote, invoice, ticket, health])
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
    yield client, "lead-c360-1"
    app.dependency_overrides.clear()


def test_commercial_360_aggregation(comm_360_env):
    client, lead_id = comm_360_env

    resp = client.get(f"/customers/{lead_id}/commercial-360")
    assert resp.status_code == 200
    data = resp.json()

    # Lead details
    assert data["lead"]["company_name"] == "Apex Aerospace Industries"
    assert data["lead"]["lifecycle_stage"] == "customer"

    # Contacts
    assert len(data["contacts"]) >= 1
    assert data["contacts"][0]["name"] == "Vikram Seth"

    # Opportunities & Financial Summary
    assert len(data["opportunities"]) >= 1
    assert data["financial_summary"]["closed_won_revenue"] == 1250000.0

    # Quotes & Invoices
    assert len(data["quotes"]) >= 1
    assert data["quotes"][0]["quote_number"] == "QT-2026-001"
    assert len(data["invoices"]) >= 1
    assert data["invoices"][0]["status"] == "paid"

    # Support & Health
    assert len(data["support_tickets"]) >= 1
    assert data["support_tickets"][0]["ticket_number"] == "TCK-1002"
    assert data["health"]["health_score"] == 94
    assert data["health"]["onboarding_pct"] == 100
