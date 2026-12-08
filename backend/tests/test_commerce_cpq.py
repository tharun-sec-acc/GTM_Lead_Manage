"""Tests for Commerce, CPQ Quotes, Invoices, Proposals & Payment Links."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app


@pytest.fixture
def comm_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'comm_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    with factory() as session:
        org_a = Organization(id="org-comm-a", name="Commerce Org A", slug="comm-a", plan="pro")
        org_b = Organization(id="org-comm-b", name="Commerce Org B", slug="comm-b", plan="pro")
        user = User(
            id="user-comm-owner",
            email="owner@commerce.com",
            hashed_password=hash_password("password123"),
            full_name="Commerce Owner",
        )
        mem = OrganizationMember(organization_id=org_a.id, user_id=user.id, role="owner", status="active")
        session.add_all([org_a, org_b, user, mem])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


def auth_headers(token: str, org_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


def test_product_catalog_lifecycle(comm_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-comm-owner", "org-comm-a", "owner")
    headers = auth_headers(token, "org-comm-a")

    # 1. Create Product
    res = client.post(
        "/commerce/products",
        headers=headers,
        json={
            "name": "Enterprise GTM Platform",
            "sku": "GTM-ENT-001",
            "category": "Software",
            "unit_price": 5000.0,
            "currency": "USD",
            "recurring_interval": "year",
        },
    )
    assert res.status_code == 201
    prod = res.json()
    assert prod["name"] == "Enterprise GTM Platform"
    assert prod["sku"] == "GTM-ENT-001"
    assert prod["unit_price"] == 5000.0

    # 2. Duplicate SKU in same org rejected
    res_dup = client.post(
        "/commerce/products",
        headers=headers,
        json={
            "name": "Duplicate SKU",
            "sku": "GTM-ENT-001",
            "unit_price": 2000.0,
        },
    )
    assert res_dup.status_code == 409

    # 3. List Products
    res_list = client.get("/commerce/products", headers=headers)
    assert res_list.status_code == 200
    assert len(res_list.json()) == 1


def test_quote_cpq_calculation(comm_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-comm-owner", "org-comm-a", "owner")
    headers = auth_headers(token, "org-comm-a")

    res = client.post(
        "/commerce/quotes",
        headers=headers,
        json={
            "title": "Zyrotek AI Enterprise Implementation",
            "customer_name": "Acme Corp",
            "customer_email": "procurement@acme.com",
            "currency": "USD",
            "tax_amount": 250.0,
            "items": [
                {
                    "description": "Annual Platform License",
                    "quantity": 1.0,
                    "unit_price": 10000.0,
                    "discount_pct": 10.0,  # $1,000 off -> $9,000
                },
                {
                    "description": "Implementation Onboarding",
                    "quantity": 2.0,
                    "unit_price": 1500.0,
                    "discount_pct": 0.0,  # $3,000
                },
            ],
        },
    )
    assert res.status_code == 201
    quote = res.json()
    assert quote["subtotal"] == 13000.0
    assert quote["discount_amount"] == 1000.0
    assert quote["tax_amount"] == 250.0
    assert quote["total_amount"] == 12250.0  # 13000 - 1000 + 250
    assert quote["status"] == "draft"
    assert len(quote["items"]) == 2


def test_proposal_signature_flow(comm_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-comm-owner", "org-comm-a", "owner")
    headers = auth_headers(token, "org-comm-a")

    # 1. Create Proposal
    res = client.post(
        "/commerce/proposals",
        headers=headers,
        json={
            "title": "Master Services Agreement",
            "content_html": "<h1>Agreement</h1><p>Terms and scope of delivery.</p>",
        },
    )
    assert res.status_code == 201
    proposal = res.json()
    proposal_id = proposal["id"]
    assert proposal["status"] == "draft"

    # 2. Electronic signature
    res_sign = client.post(
        f"/commerce/proposals/{proposal_id}/sign",
        headers=headers,
        json={
            "e_signature_name": "Jane Doe",
            "e_signature_email": "jane@acme.com",
        },
    )
    assert res_sign.status_code == 200
    signed = res_sign.json()
    assert signed["status"] == "signed"
    assert signed["e_signature_name"] == "Jane Doe"


def test_invoice_and_payment_link(comm_db, monkeypatch):
    client = TestClient(app)
    token, _, _ = create_access_token("user-comm-owner", "org-comm-a", "owner")
    headers = auth_headers(token, "org-comm-a")

    # 1. Create Invoice
    res_inv = client.post(
        "/commerce/invoices",
        headers=headers,
        json={
            "customer_name": "Acme Corp",
            "customer_email": "billing@acme.com",
            "amount": 5000.0,
            "tax_amount": 500.0,
            "currency": "USD",
        },
    )
    assert res_inv.status_code == 201
    inv = res_inv.json()
    assert inv["total_amount"] == 5500.0
    assert inv["status"] == "draft"

    from app.config import settings

    monkeypatch.setattr(settings, "allow_provider_simulation", True)
    # 2. Create Payment Link
    res_link = client.post(
        "/commerce/payment-links",
        headers=headers,
        json={
            "invoice_id": inv["id"],
            "amount": 5500.0,
            "currency": "USD",
            "provider": "stripe",
        },
    )
    assert res_link.status_code == 201
    link = res_link.json()
    assert link["payment_url"].startswith("/pay/")
    assert link["status"] == "active"

    # 3. Pay Invoice
    res_pay = client.post(
        f"/commerce/invoices/{inv['id']}/pay?payment_method=stripe_card",
        headers=headers,
    )
    assert res_pay.status_code == 200
    assert res_pay.json()["status"] == "paid"
