"""Comprehensive Tests for Smart Document OCR, Tesseract Engine, Multi-Document Batch Ingestion,
and Autonomous SME Financial Agent Synchronization.

Verifies:
1. Single document OCR scanning with Tesseract & PIL image preprocessing.
2. Extraction of Indian GSTIN, PAN, Invoice Number, Invoice Date, Due Date, Total, and Outstanding Balances.
3. Autonomous Financial Agent:
   - Auto-updating `Lead.revenue`
   - Auto-updating `Lead.extra['outstanding_amount']`, `Lead.extra['gstin']`, `Lead.extra['pan']`,
     `Lead.extra['sme_financial_health']`, `Lead.extra['invoices_count']`
   - Auto-updating `Lead.custom_fields['sme_financials']`
   - Autonomous activity timeline generation on `Lead`
4. Batch multi-file ingestion via `POST /api/ocr/scan-batch`.
5. Due date overdue calculations and SME credit risk classification (healthy_settled, active_exposure, overdue_risk, critical_overdue).
6. Autonomous agent resync endpoint (`POST /api/ocr/lead/{lead_id}/resync`).
7. Telemetry & document retrieval endpoints (`GET /api/ocr/lead/{lead_id}/financial-summary` and `GET /api/ocr/lead/{lead_id}/documents`).
"""

import io
import os
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Lead
from app.crm.models import Activity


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


def create_test_invoice_image(
    invoice_number: str = "INV-2026-9812",
    gstin: str = "27AABCU9603R1ZM",
    pan: str = "AABCU9603R",
    invoice_date: str = "15/04/2026",
    due_date: str = "15/05/2026",
    total_amount: str = "Rs. 145000.00",
    outstanding_amount: str = "Rs. 45000.00",
) -> bytes:
    """Renders a clean synthetic invoice image using LiberationSans TrueType font for reliable Tesseract testing."""
    font = None
    for font_path in (
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
    ):
        if os.path.exists(font_path):
            font = ImageFont.truetype(font_path, 28)
            break
    if font is None:
        try:
            font = ImageFont.load_default(28)
        except TypeError:
            font = ImageFont.load_default()

    img = Image.new("RGB", (900, 500), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    lines = [
        "TAX INVOICE / SME ACCOUNT STATEMENT",
        f"Invoice No: {invoice_number}",
        f"GSTIN: {gstin}",
        f"PAN: {pan}",
        f"Invoice Date: {invoice_date}",
        f"Due Date: {due_date}",
        f"Total Amount: {total_amount}",
        f"Outstanding Amount: {outstanding_amount}",
        "Thank you for your business.",
    ]

    draw.text((30, 30), "\n\n".join(lines), fill=(0, 0, 0), font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_single_invoice_ocr_requires_review_before_lead_update(client, test_db):
    tenant = auth_user(client, "finance@tata.sme", "Tata SME Supply")

    # Seed an SME Lead
    with test_db() as db:
        lead = Lead(
            company_name="Apex Logistics & Freight",
            company_key="apex-logistics",
            organization_id=tenant["org_id"],
            extra={},
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)
        lead_id = lead.id

    img_bytes = create_test_invoice_image(
        invoice_number="APEX-INV-101",
        gstin="29AABCU9603R1ZM",
        pan="AABCU9603R",
        total_amount="Rs. 1,45,000.00",
        outstanding_amount="Rs. 45,000.00",
        due_date="30/12/2026",
    )

    # Upload single document
    response = client.post(
        "/api/ocr/scan-invoice",
        headers=tenant["headers"],
        data={"lead_id": lead_id, "document_type": "invoice"},
        files={"file": ("apex_invoice_101.png", img_bytes, "image/png")},
    )
    assert response.status_code == 200, response.text
    res_data = response.json()
    assert res_data["status"] == "success"
    assert res_data["extracted_data"]["gstin"] == "29AABCU9603R1ZM"
    assert res_data["extracted_data"]["invoice_number"] == "APEX-INV-101"
    assert res_data["extracted_data"]["total_amount"] == 145000.0
    assert res_data["extracted_data"]["outstanding_amount"] == 45000.0

    assert res_data["review_status"] == "needs_review"
    with test_db() as db:
        assert db.get(Lead, lead_id).revenue is None

    unreadable = client.post("/api/ocr/scan-invoice", headers=tenant["headers"],
                             data={"lead_id": lead_id}, files={"file": ("empty.pdf", b"", "application/pdf")})
    assert unreadable.status_code == 200
    assert unreadable.json()["review_status"] == "needs_review"
    assert unreadable.json()["extracted_data"].get("total_amount") is None
    missing_total = client.post(f"/api/ocr/documents/{unreadable.json()['document_id']}/approve-review",
                                headers=tenant["headers"], json={"extracted_data": {}})
    assert missing_total.status_code == 422

    approval = client.post(f"/api/ocr/documents/{res_data['document_id']}/approve-review", headers=tenant["headers"],
                           json={"extracted_data": {}})
    assert approval.status_code == 200, approval.text

    # Verify synchronization after approval.
    with test_db() as db:
        updated_lead = db.get(Lead, lead_id)
        assert updated_lead is not None
        # Revenue is updated to formatted total
        assert "145,000" in (updated_lead.revenue or "")
        # Extra fields updated
        assert updated_lead.extra.get("gstin") == "29AABCU9603R1ZM"
        assert updated_lead.extra.get("pan") == "AABCU9603R"
        assert "45,000" in updated_lead.extra.get("outstanding_amount", "")
        assert updated_lead.extra.get("invoices_count") == 1
        assert updated_lead.extra.get("sme_financial_health") in ["healthy_settled", "active_exposure"]

        # Custom fields detailed financials
        cf = updated_lead.custom_fields or {}
        assert "sme_financials" in cf
        assert cf["sme_financials"]["cumulative_total_invoiced"] == 145000.0
        assert cf["sme_financials"]["cumulative_outstanding"] == 45000.0

        # Autonomous timeline activity
        activities = db.query(Activity).filter(Activity.lead_id == lead_id).all()
        assert len(activities) >= 1
        assert any("Reviewed invoice totals" in a.subject for a in activities)


def test_batch_multi_document_ocr_and_cumulative_aggregation(client, test_db):
    tenant = auth_user(client, "cfo@vrl.fleet", "VRL Logistics Fleet")

    # Seed an SME Lead
    with test_db() as db:
        lead = Lead(
            company_name="VRL Hub Express",
            company_key="vrl-hub-express",
            organization_id=tenant["org_id"],
            extra={},
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)
        lead_id = lead.id

    # Create 2 distinct invoices
    doc1_bytes = create_test_invoice_image(
        invoice_number="VRL-INV-001",
        total_amount="Rs. 100000.00",
        outstanding_amount="Rs. 30000.00",
        due_date="31/12/2026",
    )
    doc2_bytes = create_test_invoice_image(
        invoice_number="VRL-INV-002",
        total_amount="Rs. 50000.00",
        outstanding_amount="Rs. 20000.00",
        due_date="31/12/2026",
    )

    # Batch upload both files
    response = client.post(
        "/api/ocr/scan-batch",
        headers=tenant["headers"],
        data={"lead_id": lead_id, "document_type": "invoice"},
        files=[
            ("files", ("invoice_001.png", doc1_bytes, "image/png")),
            ("files", ("invoice_002.png", doc2_bytes, "image/png")),
        ],
    )
    assert response.status_code == 200, response.text
    batch_data = response.json()
    assert batch_data["status"] == "success"
    assert batch_data["processed_count"] == 2

    assert all(doc["review_status"] == "needs_review" for doc in batch_data["documents"])
    for doc in batch_data["documents"]:
        approved = client.post(f"/api/ocr/documents/{doc['id']}/approve-review", headers=tenant["headers"],
                               json={"extracted_data": {}})
        assert approved.status_code == 200, approved.text

    # Verify Lead record
    with test_db() as db:
        updated_lead = db.get(Lead, lead_id)
        assert "150,000" in (updated_lead.revenue or "")
        assert "50,000" in updated_lead.extra.get("outstanding_amount", "")
        assert updated_lead.extra.get("invoices_count") == 2


def test_overdue_invoice_risk_detection(client, test_db):
    tenant = auth_user(client, "risk@fintech.os", "Fintech OS")

    with test_db() as db:
        lead = Lead(
            company_name="Defaulted Creditor SME",
            company_key="defaulted-creditor",
            organization_id=tenant["org_id"],
            extra={},
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)
        lead_id = lead.id

    # Create an invoice that was due way in the past (e.g. 01/01/2024)
    overdue_img = create_test_invoice_image(
        invoice_number="OVERDUE-999",
        total_amount="Rs. 250000.00",
        outstanding_amount="Rs. 250000.00",
        due_date="01/01/2024",
    )

    response = client.post(
        "/api/ocr/scan-invoice",
        headers=tenant["headers"],
        data={"lead_id": lead_id, "document_type": "invoice"},
        files={"file": ("overdue_bill.png", overdue_img, "image/png")},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["extracted_data"]["is_overdue"] is True

    approved = client.post(f"/api/ocr/documents/{data['document_id']}/approve-review", headers=tenant["headers"],
                           json={"extracted_data": {}})
    assert approved.status_code == 200, approved.text

    # Verify risk status after review.
    with test_db() as db:
        updated_lead = db.get(Lead, lead_id)
        assert updated_lead.extra.get("sme_financial_health") in ["overdue_risk", "critical_overdue"]
        assert updated_lead.extra.get("overdue_count") == 1


def test_resync_and_telemetry_endpoints(client, test_db):
    tenant = auth_user(client, "auditor@revos.ai", "RevOS Auditor")

    with test_db() as db:
        lead = Lead(
            company_name="Telemetry Test SME",
            company_key="telemetry-test",
            organization_id=tenant["org_id"],
            extra={},
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)
        lead_id = lead.id

    doc_bytes = create_test_invoice_image(
        invoice_number="SYNC-01",
        total_amount="Rs. 80000.00",
        outstanding_amount="Rs. 0.00",
        due_date="15/10/2027",
    )
    scan = client.post(
        "/api/ocr/scan-invoice",
        headers=tenant["headers"],
        data={"lead_id": lead_id, "document_type": "invoice"},
        files={"file": ("sync_invoice.png", doc_bytes, "image/png")},
    )

    approved = client.post(f"/api/ocr/documents/{scan.json()['document_id']}/approve-review", headers=tenant["headers"],
                           json={"extracted_data": {}})
    assert approved.status_code == 200, approved.text

    # 1. Test Resync endpoint
    resync_res = client.post(
        f"/api/ocr/lead/{lead_id}/resync",
        headers=tenant["headers"],
    )
    assert resync_res.status_code == 200, resync_res.text
    assert resync_res.json()["status"] == "success"

    # 2. Test Financial Summary endpoint
    summary_res = client.get(
        f"/api/ocr/lead/{lead_id}/financial-summary",
        headers=tenant["headers"],
    )
    assert summary_res.status_code == 200, summary_res.text
    s_data = summary_res.json()
    assert s_data["lead_id"] == lead_id
    assert s_data["invoices_count"] == 1
    assert s_data["financial_health"] == "healthy_settled"

    # 3. Test Documents History endpoint
    docs_res = client.get(
        f"/api/ocr/lead/{lead_id}/documents",
        headers=tenant["headers"],
    )
    assert docs_res.status_code == 200, docs_res.text
    docs = docs_res.json()
    assert len(docs) == 1
    assert docs[0]["filename"] == "sync_invoice.png"
    assert "raw_text" in docs[0]
    assert docs[0]["extracted_data"]["invoice_number"] == "SYNC-01"
