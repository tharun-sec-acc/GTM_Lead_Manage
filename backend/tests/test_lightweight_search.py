"""Tests for Lightweight Semantic Search Engine across all RevOS dimensions."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.customers.models import SupportTicket
from app.database import Base, get_db
from app.main import app
from app.models import Contact, Lead
from app.crm.models import Opportunity, Pipeline, PipelineStage
from app.commerce.models import Invoice
from app.projects.models import Project, ProjectTask
from app.studio.models import WhatsAppTemplate
from app.search.engine import parse_query_semantics, execute_lightweight_search


@pytest.fixture
def search_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'search_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    with factory() as session:
        # Organization A
        org_a = Organization(id="org-search-a", name="Search Org A", slug="search-a", plan="pro")
        user_a = User(
            id="user-search-a",
            email="search-admin@orga.com",
            hashed_password=hash_password("password123"),
            full_name="Search Admin",
        )
        mem_a = OrganizationMember(organization_id=org_a.id, user_id=user_a.id, role="admin", status="active")

        # Organization B (for multi-tenant isolation testing)
        org_b = Organization(id="org-search-b", name="Search Org B", slug="search-b", plan="pro")
        user_b = User(
            id="user-search-b",
            email="search-admin@orgb.com",
            hashed_password=hash_password("password123"),
            full_name="Other Org Admin",
        )
        mem_b = OrganizationMember(organization_id=org_b.id, user_id=user_b.id, role="admin", status="active")

        # Pipelines
        pipeline_a = Pipeline(id="pipe-a-01", organization_id=org_a.id, name="Standard Sales Pipeline")
        stage_a = PipelineStage(id="stage-a-01", pipeline_id=pipeline_a.id, name="Negotiation", position=1)

        # Seed data for Org A
        lead_ka = Lead(
            id="lead-ka-01",
            organization_id=org_a.id,
            company_name="Bengaluru HighTech Logistics",
            company_key="bengaluru-hightech",
            location="Bengaluru, Karnataka",
            industry="Logistics & Supply Chain",
            lifecycle_stage="customer",
        )
        contact_ka = Contact(
            id="cont-ka-01",
            organization_id=org_a.id,
            lead_id=lead_ka.id,
            name="Ramesh Kumar",
            title="Chief Technology Officer",
            email="ramesh@bengaluruhightech.in",
            phone="+919888877771",
            is_key_decision_maker=True,
        )
        ticket_voice = SupportTicket(
            id="tkt-voice-01",
            organization_id=org_a.id,
            lead_id=lead_ka.id,
            ticket_number="TICK-VOICE-8801",
            subject="High Sarvam Voice agent latency in Kannada outbound streams",
            description="Our telemetry shows 1.4s packet delays when running voice calling workflows.",
            priority="urgent",
            status="open",
            product_affected="Sarvam Voice Calling",
            contact_email="ramesh@bengaluruhightech.in",
        )
        deal_ka = Opportunity(
            id="deal-ka-01",
            organization_id=org_a.id,
            lead_id=lead_ka.id,
            pipeline_id=pipeline_a.id,
            stage_id=stage_a.id,
            name="Enterprise Voice Calling & Telephony AI Expansion",
            amount_cents=50000000,
            status="open",
        )
        inv_ka = Invoice(
            id="inv-ka-01",
            organization_id=org_a.id,
            invoice_number="INV-2026-KA-001",
            customer_name="Bengaluru HighTech Logistics",
            customer_email="ramesh@bengaluruhightech.in",
            amount=500000.0,
            total_amount=590000.0,
            status="overdue",
        )
        proj_ka = Project(
            id="proj-ka-01",
            organization_id=org_a.id,
            lead_id=lead_ka.id,
            name="Sarvam Telephony Dial Plan Rollout",
            client_name="Bengaluru HighTech Logistics",
            status="in_progress",
        )
        task_ka = ProjectTask(
            id="task-ka-01",
            project_id=proj_ka.id,
            title="Calibrate Kannada acoustic neural model weights",
            priority="high",
            status="todo",
        )
        wa_tpl = WhatsAppTemplate(
            id="wa-tpl-01",
            organization_id=org_a.id,
            name="lead_voice_call_reminder",
            category="UTILITY",
            meta_status="approved",
            body_text="Hello {{1}}, our Sarvam AI executive tried calling you regarding your enquiry.",
        )

        # Seed data for Org B (should never appear in Org A's search)
        lead_secret_b = Lead(
            id="lead-b-secret",
            organization_id=org_b.id,
            company_name="Secret Competitor Pvt Ltd",
            company_key="secret-competitor",
            location="Bengaluru, Karnataka",
            industry="Logistics",
        )

        session.add_all([
            org_a, user_a, mem_a,
            org_b, user_b, mem_b,
            pipeline_a, stage_a,
            lead_ka, contact_ka, ticket_voice, deal_ka, inv_ka, proj_ka, task_ka, wa_tpl,
            lead_secret_b
        ])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


def auth_headers(token: str, org_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


def test_heuristic_semantics_parsing():
    """Verify natural query understanding extracts entities, locations, products, and priorities."""
    sem = parse_query_semantics("urgent voice call latency in Bangalore")
    assert "Karnataka" in sem.locations
    assert "Sarvam Voice Calling" in sem.products
    assert "urgent" in sem.priorities
    assert sem.intent == "support_inquiry"

    sem_overdue = parse_query_semantics("find overdue invoices for logistics")
    assert sem_overdue.is_overdue is True
    assert sem_overdue.intent == "financial_audit"


def test_semantic_search_ticket_and_voice(search_db):
    """Verify semantic search ranks ticket and telephony assets on natural query."""
    with search_db() as session:
        res = execute_lightweight_search(session, "org-search-a", "urgent voice latency", limit=10)

    assert res["total"] > 0
    top_hit = res["results"][0]
    assert top_hit["type"] == "ticket"
    assert "TICK-VOICE-8801" in top_hit["title"]

    ai_search = res["ai_search"]
    assert ai_search["confidence"] >= 0.8
    assert "ticket" in ai_search["facets"]
    assert ai_search["facets"]["ticket"] >= 1
    assert "urgent" in ai_search["extracted_filters"]["priorities"]


def test_search_location_and_pipeline(search_db):
    """Verify location and company semantic lookup with facets."""
    with search_db() as session:
        res = execute_lightweight_search(session, "org-search-a", "Karnataka logistics", limit=10)

    assert res["total"] >= 1
    lead_hits = [r for r in res["results"] if r["type"] == "lead"]
    assert len(lead_hits) >= 1
    assert "Bengaluru HighTech Logistics" in lead_hits[0]["title"]
    assert res["ai_search"]["facets"]["lead"] >= 1


def test_tenant_isolation(search_db):
    """Verify Org A cannot see Org B records even when matching exact query."""
    with search_db() as session:
        res_a = execute_lightweight_search(session, "org-search-a", "Secret Competitor", limit=10)
        assert res_a["total"] == 0

        res_b = execute_lightweight_search(session, "org-search-b", "Secret Competitor", limit=10)
        assert res_b["total"] == 1
        assert res_b["results"][0]["id"] == "lead-b-secret"


def test_search_api_endpoint(search_db):
    """Verify FastAPI /api/search returns semantic structure over HTTP."""
    client = TestClient(app)
    token, _, _ = create_access_token("user-search-a", "org-search-a", "admin")
    headers = auth_headers(token, "org-search-a")

    resp = client.get("/api/search?q=urgent+voice+latency", headers=headers)
    assert resp.status_code == 200
    data = resp.json()

    assert "query" in data
    assert "ai_search" in data
    assert "summary" in data["ai_search"]
    assert "extracted_filters" in data["ai_search"]
    assert len(data["results"]) > 0
