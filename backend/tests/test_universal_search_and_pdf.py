"""Comprehensive tests for Universal Search Engine (BM25 & NLP Intent) and
ReportLab SME Statement of Account & Ledger PDF Generation.
"""

import io
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Lead, Contact
from app.crm.models import Opportunity
from app.projects.models import Project, ProjectTask
from app.studio.models import LeadDocumentOCR, PulseBotFlow, WhatsAppTemplate
from app.advertising.models import AdCampaign, LeadCaptureForm, AdConnection


@pytest.fixture
def test_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(test_db):
    return TestClient(app)


def auth_user(client: TestClient, email: str, org_name: str) -> dict:
    res = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "Password12345!",
            "full_name": email.split("@")[0].title(),
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    token = data["access_token"]
    return {
        "access_token": token,
        "headers": {"Authorization": f"Bearer {token}"},
        "org_id": data["organization"]["id"],
    }


def test_universal_search_multi_entity(client, test_db):
    tenant = auth_user(client, "searcher@revos.ai", "Universal OS Corp")
    org_id = tenant["org_id"]

    with test_db() as db:
        # 1. Lead
        lead = Lead(
            company_name="InsightPilots Electric Logistics",
            company_key="insightpilots-electric",
            organization_id=org_id,
            extra={"gstin": "29AABCU9603R1ZM", "sme_financial_health": "active_exposure"},
        )
        db.add(lead)
        db.flush()

        # 2. Project
        proj = Project(
            name="InsightPilots Fleet Telematics Rollout",
            client_name="InsightPilots Electric",
            organization_id=org_id,
            status="active",
        )
        db.add(proj)
        db.flush()

        # 3. Invoice
        doc = LeadDocumentOCR(
            filename="insightpilots_tax_invoice.pdf",
            lead_id=lead.id,
            organization_id=org_id,
            extracted_data={"invoice_number": "SOL-998", "total_amount": 180000.0, "outstanding_amount": 40000.0},
        )
        db.add(doc)

        # 4. Bot Flow
        bot = PulseBotFlow(
            name="InsightPilots Onboarding Bot",
            trigger_keyword="insightpilots_help",
            organization_id=org_id,
            nodes=[],
        )
        db.add(bot)
        db.commit()

    # Search for "InsightPilots"
    res = client.get("/search?q=InsightPilots&limit=20", headers=tenant["headers"])
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["total"] >= 3

    types_found = {item["type"] for item in data["results"]}
    assert "lead" in types_found
    assert "project" in types_found
    assert "invoice" in types_found


def test_search_nlp_intent_routing(client, test_db):
    tenant = auth_user(client, "nlp@revos.ai", "NLP Intent Corp")
    org_id = tenant["org_id"]

    with test_db() as db:
        lead = Lead(
            company_name="Overdue Transport Limited",
            company_key="overdue-transport",
            organization_id=org_id,
            extra={"sme_financial_health": "critical_overdue", "outstanding_amount": "₹ 1,50,000.00"},
        )
        db.add(lead)
        db.flush()

        doc = LeadDocumentOCR(
            filename="overdue_challan.png",
            lead_id=lead.id,
            organization_id=org_id,
            extracted_data={"invoice_number": "OD-123", "is_overdue": True, "outstanding_amount": 150000.0},
        )
        db.add(doc)
        db.commit()

    # Query with natural language keyword "overdue"
    res = client.get("/search?q=overdue&limit=10", headers=tenant["headers"])
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["total"] >= 1
    # Check that overdue lead or invoice is returned
    titles = [item["title"] for item in data["results"]]
    assert any("Overdue" in t for t in titles)


def test_sme_ledger_pdf_export(client, test_db):
    tenant = auth_user(client, "cfo@mahindra.sme", "Mahindra SME Fleet")
    org_id = tenant["org_id"]

    with test_db() as db:
        lead = Lead(
            company_name="Chakan Precision Forgings",
            company_key="chakan-precision",
            organization_id=org_id,
            industry="Automotive Components",
            location="Chakan, Pune",
            extra={
                "gstin": "27AABCU9603R1ZM",
                "pan": "AABCU9603R",
                "outstanding_amount": "₹ 75,000.00",
                "total_invoiced": "₹ 2,50,000.00",
                "sme_financial_health": "active_exposure",
            },
        )
        db.add(lead)
        db.flush()
        lead_id = lead.id

        doc1 = LeadDocumentOCR(
            filename="forging_batch_invoice_01.pdf",
            lead_id=lead_id,
            organization_id=org_id,
            extracted_data={
                "invoice_number": "CPF-2026-01",
                "invoice_date": "10/05/2026",
                "due_date": "10/06/2026",
                "total_amount": 150000.0,
                "outstanding_amount": 0.0,
                "payment_status": "paid",
            },
        )
        doc2 = LeadDocumentOCR(
            filename="forging_batch_invoice_02.pdf",
            lead_id=lead_id,
            organization_id=org_id,
            extracted_data={
                "invoice_number": "CPF-2026-02",
                "invoice_date": "15/06/2026",
                "due_date": "15/07/2026",
                "total_amount": 100000.0,
                "outstanding_amount": 75000.0,
                "payment_status": "partially_paid",
            },
        )
        db.add(doc1)
        db.add(doc2)
        db.commit()

    # Call PDF export endpoint
    res = client.get(f"/api/ocr/lead/{lead_id}/export-pdf", headers=tenant["headers"])
    assert res.status_code == 200, res.text
    assert res.headers["content-type"] == "application/pdf"
    assert "attachment" in res.headers.get("content-disposition", "")
    assert "Chakan_Precision_Forgings_Statement_of_Account.pdf" in res.headers.get("content-disposition", "")

    # Check valid PDF magic header (%PDF-)
    content = res.content
    assert content.startswith(b"%PDF-")
    assert len(content) > 1000, f"PDF file size too small: {len(content)} bytes"
