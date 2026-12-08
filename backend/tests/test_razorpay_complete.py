"""Comprehensive Test Suite for RevOS Razorpay Integration:
- Order creation & Rupee-to-Paise conversion
- Payment link creation & hosted UPI QR flow
- HMAC-SHA256 signature verification & tamper prevention
- End-to-end Invoice payment verification & CRM activity timeline logging
- Recurring subscription mandate & retainer plan setup
- Payment refund processing
- Webhook signature verification (X-Razorpay-Signature) & invoice auto-reconciliation
- Tenant isolation & BYO Razorpay credential handling
- Platform RevOS SaaS subscription upgrades via Razorpay
"""
import hmac
import hashlib
import json
import pytest
import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.commerce.models import Invoice, PaymentLink, Quote
from app.commerce.razorpay import RazorpayService
from app.crm.models import Activity
from app.billing.models import Plan, Subscription
from app.tenant_integrations.service import save_tenant_credential


@pytest.fixture(autouse=True)
def enable_razorpay_simulation(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "allow_provider_simulation", True)


@pytest.fixture
def rzp_db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'rzp_test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    with factory() as session:
        # Organization A
        org_a = Organization(id="org-rzp-a", name="RevOS Corp A", slug="revos-a", plan="pro")
        user_a = User(
            id="user-rzp-owner-a",
            email="owner@revosa.com",
            hashed_password=hash_password("password123"),
            full_name="RevOS Owner A",
        )
        mem_a = OrganizationMember(
            organization_id=org_a.id, user_id=user_a.id, role="owner", status="active"
        )

        # Organization B (for multi-tenant isolation testing)
        org_b = Organization(id="org-rzp-b", name="Tenant Org B", slug="tenant-b", plan="free")
        user_b = User(
            id="user-rzp-owner-b",
            email="owner@tenantb.com",
            hashed_password=hash_password("password123"),
            full_name="Tenant Owner B",
        )
        mem_b = OrganizationMember(
            organization_id=org_b.id, user_id=user_b.id, role="owner", status="active"
        )

        # RevOS Billing Plans
        starter_plan = Plan(
            code="starter",
            name="Starter Plan",
            price_cents=199900,  # ₹1,999
            currency="INR",
            billing_interval="month",
            is_active=True,
            is_public=True,
        )
        growth_plan = Plan(
            code="growth",
            name="Growth Plan",
            price_cents=499900,  # ₹4,999
            currency="INR",
            billing_interval="month",
            is_active=True,
            is_public=True,
        )

        session.add_all([org_a, org_b, user_a, user_b, mem_a, mem_b, starter_plan, growth_plan])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


def auth_headers(token: str, org_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


# ==============================================================================
# 1. CORE RAZORPAY SERVICE UNIT TESTS
# ==============================================================================

def test_razorpay_service_operations():
    """Verify order creation, paise calculation, links, customer, plans, and refunds."""
    service = RazorpayService(key_id="rzp_test_placeholder", key_secret="rzp_secret_placeholder")

    # 1. Order creation (₹5,000 -> 500,000 paise)
    order = service.create_order(amount_inr=5000.0, receipt="rcpt_1001", notes={"deal": "D-101"})
    assert order["amount"] == 500000
    assert order["currency"] == "INR"
    assert order["receipt"] == "rcpt_1001"
    assert order["status"] == "created"
    assert order["id"].startswith("order_")

    # 2. Payment link creation
    plink = service.create_payment_link(
        amount_inr=2500.0,
        customer_name="Rahul Sharma",
        customer_email="rahul@example.com",
        customer_phone="+919876543210",
        description="SME Lead Gen Retainer",
    )
    assert plink["amount"] == 2500.0
    assert plink["link_id"].startswith("plink_")
    assert "rzp.io" in plink["short_url"]

    # 3. Customer creation
    cust = service.create_customer(name="Rahul Sharma", email="rahul@example.com")
    assert cust["id"].startswith("cust_")
    assert cust["name"] == "Rahul Sharma"

    # 4. Recurring Subscription Plan & Mandate
    plan = service.create_subscription_plan(
        name="Enterprise Retainer",
        amount_inr=15000.0,
        period="monthly",
        interval=1,
    )
    assert plan["id"].startswith("plan_")
    assert plan["item"]["amount"] == 1500000
    assert plan["period"] == "monthly"

    sub = service.create_subscription(plan_id=plan["id"], total_count=12)
    assert sub["id"].startswith("sub_")
    assert sub["total_count"] == 12
    assert sub["status"] == "active"

    # 5. Refund
    refund = service.create_refund(payment_id="pay_test_12345", amount_inr=1000.0)
    assert refund["id"].startswith("rfnd_")
    assert refund["amount"] == 100000
    assert refund["status"] == "processed"


def test_razorpay_hmac_signature_verification():
    """Verify HMAC-SHA256 signature calculation, validation, and tamper prevention."""
    key_secret = "super_secure_razorpay_secret_123"
    service = RazorpayService(key_id="rzp_live_testkey123", key_secret=key_secret)

    order_id = "order_EK1234567890"
    payment_id = "pay_EK0987654321"

    # Compute valid signature
    valid_sig = service.generate_signature(order_id, payment_id)
    assert isinstance(valid_sig, str) and len(valid_sig) == 64

    # Verification must succeed with identical payload
    assert service.verify_payment_signature(order_id, payment_id, valid_sig) is True

    # Tampered signature must fail
    tampered_sig = valid_sig[:-4] + "ffff"
    assert service.verify_payment_signature(order_id, payment_id, tampered_sig) is False

    # Tampered order or payment must fail
    assert service.verify_payment_signature("order_tampered", payment_id, valid_sig) is False
    assert service.verify_payment_signature(order_id, "pay_tampered", valid_sig) is False

    # Webhook signature verification
    body = b'{"event":"payment.captured","payload":{"payment":{"entity":{"id":"pay_123"}}}}'
    wh_secret = "whsec_live_9999"
    wh_sig = RazorpayService.generate_webhook_signature(body, wh_secret)
    assert service.verify_webhook_signature(body, wh_sig, wh_secret) is True
    assert service.verify_webhook_signature(body, "invalid_sig", wh_secret) is False


# ==============================================================================
# 2. COMMERCE RAZORPAY API ENDPOINTS
# ==============================================================================

def test_commerce_razorpay_order_and_payment_verification(rzp_db):
    """End-to-end: Create invoice, generate Razorpay order, verify payment, settle invoice and log CRM activity."""
    client = TestClient(app)
    token_a, _, _ = create_access_token("user-rzp-owner-a", "org-rzp-a", "owner")
    headers_a = auth_headers(token_a, "org-rzp-a")

    # 1. Create Invoice in Org A
    inv_res = client.post(
        "/commerce/invoices",
        headers=headers_a,
        json={
            "customer_name": "Bharat Corp",
            "customer_email": "finance@bharatcorp.in",
            "amount": 20000.0,
            "tax_amount": 3600.0,  # 18% GST
            "currency": "INR",
            "notes": "Q1 RevOS Deployment",
        },
    )
    assert inv_res.status_code == 201
    invoice = inv_res.json()
    assert invoice["total_amount"] == 23600.0
    assert invoice["status"] == "draft"

    # 2. Create Razorpay Order linked to the invoice
    order_res = client.post(
        "/commerce/razorpay/order",
        headers=headers_a,
        json={
            "amount": invoice["total_amount"],
            "currency": "INR",
            "invoice_id": invoice["id"],
        },
    )
    assert order_res.status_code == 201
    order_data = order_res.json()
    assert order_data["order_id"].startswith("order_")
    assert order_data["amount"] == 2360000  # ₹23,600 * 100 paise
    assert order_data["currency"] == "INR"
    assert order_data["invoice_id"] == invoice["id"]
    assert order_data["is_simulated"] is True  # unconfigured placeholder

    # 3. Simulate payment verification
    order_id = order_data["order_id"]
    payment_id = "pay_sim_99887766"
    sim_signature = "sim_test_signature_valid"

    verify_res = client.post(
        "/commerce/razorpay/verify-payment",
        headers=headers_a,
        json={
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": sim_signature,
            "invoice_id": invoice["id"],
        },
    )
    assert verify_res.status_code == 200
    verify_data = verify_res.json()
    assert verify_data["success"] is True
    assert verify_data["status"] == "paid"
    assert verify_data["payment_id"] == payment_id

    # 4. Verify Invoice is marked PAID in database
    with rzp_db() as session:
        db_inv = session.scalar(select(Invoice).where(Invoice.id == invoice["id"]))
        assert db_inv is not None
        assert db_inv.status == "paid"
        assert db_inv.payment_method == "razorpay_simulated"
        assert db_inv.paid_at is not None

        # Verify CRM Activity timeline is logged
        act = session.scalar(
            select(Activity).where(
                Activity.organization_id == "org-rzp-a",
                Activity.subject.contains("Razorpay Payment Received"),
            )
        )
        assert act is not None
        assert payment_id in act.body


def test_commerce_razorpay_payment_link_and_subscriptions(rzp_db):
    """Test generating dynamic payment links and recurring subscription plans."""
    client = TestClient(app)
    token_a, _, _ = create_access_token("user-rzp-owner-a", "org-rzp-a", "owner")
    headers_a = auth_headers(token_a, "org-rzp-a")

    # 1. Create Hosted Payment Link
    link_res = client.post(
        "/commerce/razorpay/payment-link",
        headers=headers_a,
        json={
            "amount": 7500.0,
            "customer_name": "Vikas Patel",
            "customer_email": "vikas@patelenterprises.com",
            "customer_phone": "+919811223344",
            "description": "Monthly Lead Generation Retainer",
        },
    )
    assert link_res.status_code == 201
    link_data = link_res.json()
    assert link_data["link_id"].startswith("plink_")
    assert link_data["amount"] == 7500.0
    assert "rzp.io" in link_data["short_url"]

    # Verify record in commerce_payment_links
    with rzp_db() as session:
        stored_link = session.scalar(
            select(PaymentLink).where(PaymentLink.external_id == link_data["link_id"])
        )
        assert stored_link is not None
        assert stored_link.provider == "razorpay"
        assert stored_link.status == "active"

    # 2. Create Retainer Subscription Plan
    sub_res = client.post(
        "/commerce/razorpay/subscription",
        headers=headers_a,
        json={
            "plan_name": "Enterprise GTM Retainer",
            "amount": 25000.0,
            "period": "monthly",
            "interval": 1,
            "total_count": 12,
        },
    )
    assert sub_res.status_code == 201
    sub_data = sub_res.json()
    assert sub_data["subscription_id"].startswith("sub_")
    assert sub_data["plan_id"].startswith("plan_")
    assert sub_data["status"] == "active"
    assert sub_data["amount"] == 25000.0


def test_commerce_razorpay_refund(rzp_db):
    """Test payment refund processing and invoice notation."""
    client = TestClient(app)
    token_a, _, _ = create_access_token("user-rzp-owner-a", "org-rzp-a", "owner")
    headers_a = auth_headers(token_a, "org-rzp-a")

    # Create and pay invoice
    inv_res = client.post(
        "/commerce/invoices",
        headers=headers_a,
        json={
            "customer_name": "Refund Client",
            "customer_email": "refund@client.com",
            "amount": 5000.0,
            "currency": "INR",
        },
    )
    inv_id = inv_res.json()["id"]

    # Issue refund
    ref_res = client.post(
        "/commerce/razorpay/refund",
        headers=headers_a,
        json={
            "payment_id": "pay_test_refund_555",
            "amount": 5000.0,
            "invoice_id": inv_id,
        },
    )
    assert ref_res.status_code == 200
    ref_data = ref_res.json()
    assert ref_data["refund_id"].startswith("rfnd_")
    assert ref_data["status"] == "processed"

    # Verify invoice was annotated
    with rzp_db() as session:
        inv = session.scalar(select(Invoice).where(Invoice.id == inv_id))
        assert "Refunded" in inv.notes


# ==============================================================================
# 3. WEBHOOK VERIFICATION & AUTO-SETTLEMENT
# ==============================================================================

def test_razorpay_webhook_signature_and_auto_settlement(rzp_db, monkeypatch):
    """Test asynchronous Razorpay webhook handling and signature verification."""
    client = TestClient(app)

    # 1. Configure tenant BYO webhook secret for Org A
    webhook_secret = "whsec_test_secret_789"
    with rzp_db() as session:
        save_tenant_credential(
            session=session,
            org_id="org-rzp-a",
            provider="razorpay",
            secret_data={
                "key_id": "rzp_live_tenant_a",
                "key_secret": "tenant_a_secret_key",
                "webhook_secret": webhook_secret,
            },
            public_settings={},
        )
        session.commit()

        # Create an unpaid invoice for Org A
        inv = Invoice(
            organization_id="org-rzp-a",
            invoice_number="INV-WH-001",
            customer_name="Webhook Co",
            customer_email="wh@example.com",
            amount=10000.0,
            tax_amount=1800.0,
            total_amount=11800.0,
            currency="INR",
            status="draft",
        )
        session.add(inv)
        session.commit()
        inv_id = inv.id

    # 2. Build webhook payload for payment.captured
    payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_liveCaptured1122",
                    "order_id": "order_live3344",
                    "amount": 1180000,
                    "currency": "INR",
                    "status": "captured",
                    "notes": {"invoice_id": inv_id, "org_id": "org-rzp-a"},
                }
            }
        },
    }
    body_bytes = json.dumps(payload).encode("utf-8")

    order = {
        "id": "order_live3344", "amount": 1180000, "currency": "INR", "status": "paid",
        "notes": {"org_id": "org-rzp-a", "type": "commerce", "invoice_id": inv_id},
    }
    payment = {
        "id": "pay_liveCaptured1122", "order_id": "order_live3344",
        "status": "captured", "amount": 1180000, "currency": "INR",
    }

    def provider_response(self, url, **kwargs):
        assert url in (
            "https://api.razorpay.com/v1/orders/order_live3344",
            "https://api.razorpay.com/v1/payments/pay_liveCaptured1122",
        )
        return httpx.Response(200, json=order if "/orders/" in url else payment, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.Client, "get", provider_response)

    # Generate valid X-Razorpay-Signature
    valid_wh_sig = RazorpayService.generate_webhook_signature(body_bytes, webhook_secret)

    # A signed notification cannot substitute for the provider's actual order details.
    order["notes"]["invoice_id"] = "another-invoice"
    rejected = client.post(
        "/commerce/razorpay/webhook?org_id=org-rzp-a", content=body_bytes,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": valid_wh_sig},
    )
    assert rejected.status_code == 409
    with rzp_db() as session:
        assert session.get(Invoice, inv_id).status == "draft"
    order["notes"]["invoice_id"] = inv_id

    # Call webhook with valid signature and matching provider data.
    res = client.post(
        f"/commerce/razorpay/webhook?org_id=org-rzp-a",
        content=body_bytes,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": valid_wh_sig},
    )
    assert res.status_code == 200
    res_data = res.json()
    assert res_data["received"] is True
    assert res_data["status"] == "processed"
    assert res_data["invoice_id"] == inv_id

    # Verify invoice is now PAID in database
    with rzp_db() as session:
        settled_inv = session.scalar(select(Invoice).where(Invoice.id == inv_id))
        assert settled_inv.status == "paid"
        assert settled_inv.payment_method == "razorpay"

    # 3. Call webhook with TAMPERED signature -> must be rejected with 400
    tampered_sig = valid_wh_sig[:-4] + "0000"
    bad_res = client.post(
        f"/commerce/razorpay/webhook?org_id=org-rzp-a",
        content=body_bytes,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": tampered_sig},
    )
    assert bad_res.status_code == 400
    assert "Invalid Razorpay webhook signature" in bad_res.json()["detail"]


# ==============================================================================
# 4. MULTI-TENANT ISOLATION
# ==============================================================================

def test_razorpay_multi_tenant_isolation(rzp_db):
    """Ensure Tenant B cannot verify or modify Tenant A's orders or invoices."""
    client = TestClient(app)
    token_a, _, _ = create_access_token("user-rzp-owner-a", "org-rzp-a", "owner")
    token_b, _, _ = create_access_token("user-rzp-owner-b", "org-rzp-b", "owner")
    headers_a = auth_headers(token_a, "org-rzp-a")
    headers_b = auth_headers(token_b, "org-rzp-b")

    # 1. Org A creates an invoice
    inv_res = client.post(
        "/commerce/invoices",
        headers=headers_a,
        json={
            "customer_name": "Org A Client",
            "customer_email": "a@client.com",
            "amount": 10000.0,
            "currency": "INR",
        },
    )
    inv_a_id = inv_res.json()["id"]

    # 2. Org B attempts to create a Razorpay order for Org A's invoice -> 404 Not Found
    order_res = client.post(
        "/commerce/razorpay/order",
        headers=headers_b,
        json={"amount": 10000.0, "currency": "INR", "invoice_id": inv_a_id},
    )
    assert order_res.status_code == 404

    # 3. Org B attempts to verify payment for Org A's invoice -> 404 Not Found
    verify_res = client.post(
        "/commerce/razorpay/verify-payment",
        headers=headers_b,
        json={
            "razorpay_order_id": "order_test",
            "razorpay_payment_id": "pay_test",
            "razorpay_signature": "sim_sig",
            "invoice_id": inv_a_id,
        },
    )
    assert verify_res.status_code == 404


# ==============================================================================
# 5. PLATFORM REVOS SAAS BILLING CHECKOUT VIA RAZORPAY
# ==============================================================================

def test_platform_billing_subscription_checkout(rzp_db):
    """Test upgrading tenant RevOS platform subscription using Razorpay."""
    client = TestClient(app)
    token_b, _, _ = create_access_token("user-rzp-owner-b", "org-rzp-b", "owner")
    headers_b = auth_headers(token_b, "org-rzp-b")

    # 1. Create Razorpay order for Growth plan upgrade
    order_res = client.post(
        "/billing/razorpay/create-order",
        headers=headers_b,
        json={"plan_code": "growth"},
    )
    assert order_res.status_code == 201
    order_data = order_res.json()
    assert order_data["order_id"].startswith("order_")
    assert order_data["plan_code"] == "growth"
    assert order_data["amount"] == 499900  # ₹4,999 in paise

    # 2. Verify payment and upgrade subscription
    verify_res = client.post(
        "/billing/razorpay/verify-payment",
        headers=headers_b,
        json={
            "razorpay_order_id": order_data["order_id"],
            "razorpay_payment_id": "pay_sub_upgrade_123",
            "razorpay_signature": "sim_valid_payment_sig",
            "plan_code": "growth",
        },
    )
    assert verify_res.status_code == 200
    state = verify_res.json()
    assert state["plan"]["code"] == "growth"
    assert state["subscription"]["plan_code"] == "growth"

    # 3. Check DB subscription provider is set to razorpay
    with rzp_db() as session:
        sub = session.scalar(
            select(Subscription).where(Subscription.organization_id == "org-rzp-b")
        )
        assert sub is not None
        assert sub.provider == "razorpay"
        assert sub.provider_subscription_id == "pay_sub_upgrade_123"


def test_unconfigured_production_gateway_disables_simulation(monkeypatch):
    from fastapi import HTTPException

    from app.config import settings

    monkeypatch.setattr(settings, "environment", "production")
    service = RazorpayService(key_id="", key_secret="")
    assert not service.verify_payment_signature("order_test", "pay_test", "sim_result")
    with pytest.raises(HTTPException) as error:
        service.create_order(100)
    assert error.value.status_code == 503
