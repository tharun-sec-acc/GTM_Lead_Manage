import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import Base, get_db
from app.auth.models import User, Organization, OrganizationMember
from app.auth.security import hash_password, create_access_token
from app.commerce.models import ProductCatalogItem, Quote, QuoteItem, ProposalContract, Invoice, PaymentLink
from app.customers.models import CustomerPortalSession, SupportTicket
from app.telephony.models import TelephonySetting, CallRecord
from app.crm.models import Pipeline, PipelineStage, Opportunity
from app.models import Lead


@pytest.fixture
def test_setup(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'adv_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    with factory() as session:
        org = Organization(id="org-omni", name="Omni Blueprint Org", slug="omni-blueprint-org", plan="enterprise")
        user = User(
            id="user-omni",
            email="owner_omni@example.com",
            hashed_password=hash_password("Secret123!"),
            full_name="Omni Architect",
            is_active=True,
        )
        member = OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role="owner",
            status="active",
        )
        pipeline = Pipeline(
            id="pipe-omni",
            organization_id=org.id,
            name="Enterprise Sales Pipeline",
            is_default=True,
        )
        stage = PipelineStage(
            id="stage-omni",
            pipeline_id=pipeline.id,
            name="Discovery & Proposal",
            position=1,
        )
        lead = Lead(
            id="lead-omni",
            organization_id=org.id,
            company_name="Starlight Aerospace",
            company_key="starlight-aerospace",
            domain="starlightaero.com",
            email="procurement@starlightaero.com",
            phone="+15550192834",
            lifecycle_stage="opportunity",
        )
        session.add_all([org, user, member, pipeline, stage, lead])
        session.commit()

    token, _, _ = create_access_token("user-omni", "org-omni", "owner")

    yield {
        "org_id": "org-omni",
        "user_id": "user-omni",
        "token": token,
        "lead_id": "lead-omni",
    }
    app.dependency_overrides.pop(get_db, None)


def test_public_proposal_view_and_sign(test_setup):
    client = TestClient(app)
    org_id = test_setup["org_id"]
    token = test_setup["token"]

    # 1. Create a CPQ Quote
    quote_res = client.post(
        "/commerce/quotes",
        headers={"Authorization": f"Bearer {token}", "X-Organization-Id": org_id},
        json={
            "title": "Satellite Engine Manufacturing Contract",
            "customer_name": "Elon Vance",
            "customer_email": "procurement@starlightaero.com",
            "currency": "USD",
            "items": [
                {
                    "description": "Orbital Propulsion Module v2",
                    "quantity": 2,
                    "unit_price": 50000.0,
                    "discount_pct": 10.0,
                }
            ],
        },
    )
    assert quote_res.status_code == 201
    quote_data = quote_res.json()
    assert quote_data["total_amount"] == 90000.0

    # 2. Generate a Proposal & Contract
    proposal_res = client.post(
        "/commerce/proposals",
        headers={"Authorization": f"Bearer {token}", "X-Organization-Id": org_id},
        json={
            "quote_id": quote_data["id"],
            "title": "Master Services & Propulsion Agreement",
            "content_html": "<h1>Agreement</h1><p>Supply of two orbital modules.</p>",
        },
    )
    assert proposal_res.status_code == 201
    proposal_id = proposal_res.json()["id"]

    # 3. Public access: External client views proposal (NO AUTH HEADERS)
    pub_view_res = client.get(f"/commerce/public/proposals/{proposal_id}")
    assert pub_view_res.status_code == 200
    assert pub_view_res.json()["title"] == "Master Services & Propulsion Agreement"
    assert pub_view_res.json()["status"] == "draft"

    # 4. Public access: External client electronically signs proposal (NO AUTH HEADERS)
    pub_sign_res = client.post(
        f"/commerce/public/proposals/{proposal_id}/sign",
        json={
            "e_signature_name": "Elon Vance",
            "e_signature_email": "procurement@starlightaero.com",
        },
    )
    assert pub_sign_res.status_code == 200
    signed_data = pub_sign_res.json()
    assert signed_data["status"] == "signed"
    assert signed_data["e_signature_name"] == "Elon Vance"
    assert signed_data["signed_at"] is not None

    # Verify linked quote is now automatically accepted
    quote_check = client.get(
        "/commerce/quotes",
        headers={"Authorization": f"Bearer {token}", "X-Organization-Id": org_id},
    )
    accepted_quote = next(q for q in quote_check.json() if q["id"] == quote_data["id"])
    assert accepted_quote["status"] == "accepted"


def test_commerce_payment_webhooks(test_setup, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "allow_provider_simulation", True)
    client = TestClient(app)
    org_id = test_setup["org_id"]
    token = test_setup["token"]

    # 1. Create an invoice
    inv_res = client.post(
        "/commerce/invoices",
        headers={"Authorization": f"Bearer {token}", "X-Organization-Id": org_id},
        json={
            "customer_name": "Starlight Aerospace",
            "customer_email": "procurement@starlightaero.com",
            "amount": 10000.0,
            "tax_amount": 1800.0,
            "currency": "USD",
        },
    )
    assert inv_res.status_code == 201
    inv_id = inv_res.json()["id"]
    assert inv_res.json()["status"] == "draft"

    # 2. Simulate incoming Stripe Webhook
    stripe_webhook_res = client.post(
        "/commerce/webhooks/stripe",
        headers={"Authorization": f"Bearer {token}", "X-Organization-Id": org_id},
        json={
            "id": "evt_stripe_test_123456",
            "type": "payment_intent.succeeded",
            "invoice_id": inv_id,
        },
    )
    assert stripe_webhook_res.status_code == 200
    assert stripe_webhook_res.json()["status"] == "processed"
    assert stripe_webhook_res.json()["invoice_id"] == inv_id

    # 3. Verify invoice is marked paid
    inv_list_res = client.get(
        "/commerce/invoices",
        headers={"Authorization": f"Bearer {token}", "X-Organization-Id": org_id},
    )
    paid_inv = next(i for i in inv_list_res.json() if i["id"] == inv_id)
    assert paid_inv["status"] == "paid"
    assert paid_inv["payment_method"] == "stripe"


def test_telephony_token_and_inbound_call(test_setup):
    client = TestClient(app)
    org_id = test_setup["org_id"]
    user_id = test_setup["user_id"]
    token = test_setup["token"]
    lead_id = test_setup["lead_id"]

    # 1. Softphone WebRTC token generation
    token_res = client.post(
        "/telephony/token",
        headers={"Authorization": f"Bearer {token}", "X-Organization-Id": org_id},
    )
    assert token_res.status_code == 200
    token_data = token_res.json()
    assert token_data["token"] is None
    assert token_data["audio_available"] is False
    assert token_data["identity"] == f"agent_{user_id}"
    assert token_data["provider"] == "mock"

    # 2. Carrier Inbound Call Webhook
    inbound_res = client.post(
        f"/telephony/webhooks/incoming?from_number=%2B15550192834&to_number=%2B18005550199&org_id={org_id}",
    )
    assert inbound_res.status_code == 201
    call_data = inbound_res.json()
    assert call_data["direction"] == "inbound"
    assert call_data["from_number"] == "+15550192834"
    assert call_data["lead_id"] == lead_id


def test_customer_portal_ticket_submission(test_setup):
    client = TestClient(app)
    org_id = test_setup["org_id"]
    token = test_setup["token"]
    lead_id = test_setup["lead_id"]

    # 1. Create a customer portal session
    session_res = client.post(
        "/customers/portal-sessions",
        headers={"Authorization": f"Bearer {token}", "X-Organization-Id": org_id},
        json={
            "lead_id": lead_id,
            "customer_email": "procurement@starlightaero.com",
            "portal_role": "client",
        },
    )
    assert session_res.status_code == 201
    access_token = session_res.json()["access_token"]

    # 2. Public client views their portal
    portal_res = client.get(f"/customers/portal/{access_token}")
    assert portal_res.status_code == 200
    assert portal_res.json()["customer_email"] == "procurement@starlightaero.com"

    # 3. Public client submits a ticket from portal
    ticket_submit_res = client.post(
        f"/customers/portal/{access_token}/tickets?subject=Propulsion+Module+Clarification&description=Need+specs+on+liquid+fuel+injector&priority=high"
    )
    assert ticket_submit_res.status_code == 201
    ticket_data = ticket_submit_res.json()
    assert ticket_data["subject"] == "Propulsion Module Clarification"
    assert ticket_data["priority"] == "high"
    assert ticket_data["lead_id"] == lead_id


def test_crm_data_migration_import(test_setup):
    client = TestClient(app, raise_server_exceptions=False)
    org_id = test_setup["org_id"]
    token = test_setup["token"]

    # Test importing data from external CRM export (HubSpot / Salesforce)
    migration_payload = {
        "source": "hubspot",
        "records": [
            {
                "Company Name": "Apex Hyperloop Inc",
                "Company Domain Name": "apexhyperloop.com",
                "Contact Email": "cto@apexhyperloop.com",
                "Phone Number": "+14155550999",
                "Deal Name": "Apex Hyperloop Q4 Track Expansion",
                "Deal Amount": "150000.0",
            },
            {
                "Company Name": "Quantum Grid Labs",
                "Company Domain Name": "quantumgrid.io",
                "Contact Email": "finance@quantumgrid.io",
                "Phone Number": "+14155550888",
            },
        ],
    }

    import_res = client.post(
        "/crm/import-migration",
        headers={"Authorization": f"Bearer {token}", "X-Organization-Id": org_id},
        json=migration_payload,
    )
    if import_res.status_code != 201:
        print("IMPORT ERR:", import_res.status_code, import_res.text)
    assert import_res.status_code == 201
    res_data = import_res.json()
    assert res_data["status"] == "success"
    assert res_data["imported_leads"] == 2
    assert res_data["imported_deals"] == 1
