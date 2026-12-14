"""Tests for the unified customer-context layer."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models import Lead
from app.customer.models import (
    CommunicationIdentity, CustomerFact, IdentityMergeAudit,
)
from app.customer import service as cust


@pytest.fixture
def cust_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'cust.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    with factory() as session:
        org = Organization(id="org-cust-a", name="Cust A", slug="cust-a",
                           plan="pro")
        org_b = Organization(id="org-cust-b", name="Cust B", slug="cust-b",
                             plan="pro")
        user = User(id="user-cust-1", email="agent@cust.com",
                    hashed_password=hash_password("password123"),
                    full_name="Cust Agent")
        mem = OrganizationMember(organization_id=org.id, user_id=user.id,
                                 role="admin", status="active")
        mem_b = OrganizationMember(organization_id=org_b.id, user_id=user.id,
                                   role="admin", status="active")
        lead = Lead(id="lead-cust-1", organization_id=org.id,
                    company_name="Acme Corp", company_key="acme",
                    email="buyer@acme.com", phone="+1 (555) 111-2222",
                    lifecycle_stage="sql", qualification_status="qualified")
        lead_b = Lead(id="lead-cust-b", organization_id=org_b.id,
                      company_name="Other Org Lead", company_key="other",
                      email="x@other.com", phone="+15559998888")
        session.add_all([org, org_b, user, mem, mem_b, lead, lead_b])
        session.commit()
    yield factory
    app.dependency_overrides.pop(get_db, None)


def _h(token, org):
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org}


# ------------------------------------------------------------ identities --

def test_identity_deterministic_link(cust_db):
    with cust_db() as s:
        ident = cust.resolve_identity(
            s, "org-cust-a", "voice", "+15551112222", source="test")
        s.commit()
        assert ident.status == "linked"
        assert ident.lead_id == "lead-cust-1"
        assert ident.address == "+15551112222"

        # Same address on another channel → separate identity, same lead
        ident2 = cust.resolve_identity(
            s, "org-cust-a", "whatsapp", "1-555-111-2222", source="test")
        s.commit()
        assert ident2.id != ident.id
        assert ident2.channel == "whatsapp"
        assert ident2.lead_id == "lead-cust-1"
        assert ident2.address == "+15551112222"


def test_identity_unresolved_and_manual_link(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-1", "org-cust-a", "admin")
    headers = _h(token, "org-cust-a")

    res = client.post("/customer/identities/resolve", headers=headers,
                      json={"channel": "messenger", "address": "PSID_12345"})
    assert res.status_code == 200
    ident = res.json()
    assert ident["status"] == "unresolved"

    res = client.post(f"/customer/identities/{ident['id']}/link",
                      headers=headers,
                      json={"lead_id": "lead-cust-1"})
    assert res.status_code == 200
    assert res.json()["status"] == "linked"

    # Audit row exists
    with cust_db() as s:
        audits = s.query(IdentityMergeAudit).all()
        assert len(audits) == 1
        assert audits[0].action == "linked"


def test_identity_never_crosses_tenants(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-1", "org-cust-b", "admin")
    headers = _h(token, "org-cust-b")
    # Org B resolves the same phone — must NOT link to org A's lead
    res = client.post("/customer/identities/resolve", headers=headers,
                      json={"channel": "voice", "address": "+15551112222"})
    assert res.status_code == 200
    assert res.json()["lead_id"] is None

    # Org B cannot link to org A's lead
    res = client.post("/customer/identities/resolve", headers=headers,
                      json={"channel": "sms", "address": "+15550000000"})
    ident_id = res.json()["id"]
    res = client.post(f"/customer/identities/{ident_id}/link",
                      headers=headers,
                      json={"lead_id": "lead-cust-1"})
    assert res.status_code == 404


# --------------------------------------------------------------- context --

def test_customer_context_payload(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-1", "org-cust-a", "admin")
    headers = _h(token, "org-cust-a")
    res = client.get("/customer/leads/lead-cust-1/context", headers=headers)
    assert res.status_code == 200
    ctx = res.json()
    assert ctx["lead"]["company_name"] == "Acme Corp"
    assert "identities" in ctx and "conversations" in ctx
    assert "recent_calls" in ctx and "opportunities" in ctx
    assert "briefing" in ctx

    res = client.get("/customer/leads/lead-cust-b/context",
                     headers=_h(token, "org-cust-a"))
    assert res.status_code == 404  # other org's lead invisible


def test_timeline_aggregation(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-1", "org-cust-a", "admin")
    headers = _h(token, "org-cust-a")

    # Create a note + a call + an inbound whatsapp message
    client.post("/customer/notes", headers=headers, json={
        "lead_id": "lead-cust-1", "subject": "Pricing discussed",
        "body": "Quoted $50k", "category": "pricing"})

    with cust_db() as s:
        from app.telephony.models import CallRecord, TelephonySetting
        ts = TelephonySetting(organization_id="org-cust-a", provider="mock",
                              phone_number="+15550100001")
        s.add(ts)
        s.flush()
        call = CallRecord(
            organization_id="org-cust-a", lead_id="lead-cust-1",
            direction="outbound", from_number="+15550100001",
            to_number="+15551112222", status="completed",
            duration_seconds=120, disposition_code="connected_interested")
        s.add(call)
        s.commit()

        from app.conversations.models import Conversation, ConversationMessage
        conv = Conversation(organization_id="org-cust-a", channel="whatsapp",
                            lead_id="lead-cust-1", status="open")
        s.add(conv)
        s.flush()
        s.add(ConversationMessage(
            organization_id="org-cust-a", conversation_id=conv.id,
            direction="inbound", channel="whatsapp",
            body="What is your pricing?", status="received"))
        s.commit()

    res = client.get("/customer/leads/lead-cust-1/timeline", headers=headers)
    assert res.status_code == 200
    items = res.json()
    types = {i["type"] for i in items}
    assert {"message", "call", "activity"} <= types
    # chronological desc
    dates = [i["occurred_at"] for i in items if i["occurred_at"]]
    assert dates == sorted(dates, reverse=True)


def test_facts_provenance_and_supersede(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-1", "org-cust-a", "admin")
    headers = _h(token, "org-cust-a")

    res = client.post("/customer/facts", headers=headers, json={
        "lead_id": "lead-cust-1", "fact_type": "budget",
        "fact_text": "Budget around $50k", "status": "ai_inferred",
        "confidence": 0.7})
    assert res.status_code == 201
    fact1 = res.json()
    assert fact1["status"] == "ai_inferred"

    res = client.post("/customer/facts", headers=headers, json={
        "lead_id": "lead-cust-1", "fact_type": "budget",
        "fact_text": "Budget confirmed at $60k", "status": "ai_inferred"})
    fact2 = res.json()

    res = client.get("/customer/leads/lead-cust-1/facts", headers=headers)
    facts = res.json()
    assert len(facts) == 1  # old inferred fact superseded
    assert facts[0]["id"] == fact2["id"]

    # Confirm the new fact
    res = client.post(f"/customer/facts/{fact2['id']}/confirm", headers=headers)
    assert res.json()["status"] == "human_confirmed"


def test_notes_crud_and_visibility(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-1", "org-cust-a", "admin")
    headers = _h(token, "org-cust-a")

    res = client.post("/customer/notes", headers=headers, json={
        "lead_id": "lead-cust-1", "subject": "Secret comp note",
        "body": "Give 20% discount", "category": "pricing",
        "visibility": "personal"})
    note = res.json()
    assert note["category"] == "pricing"

    res = client.patch(f"/customer/notes/{note['id']}", headers=headers,
                       json={"pinned": True, "body": "Give 25% discount"})
    assert res.json()["pinned"] is True
    assert len(res.json()["edit_history"]) == 1

    res = client.get("/customer/leads/lead-cust-1/notes", headers=headers)
    assert len(res.json()) == 1  # author sees own personal note


def test_briefing_deterministic_fallback(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-1", "org-cust-a", "admin")
    headers = _h(token, "org-cust-a")

    # Force deterministic path (no AI configured in test env is fine —
    # endpoint falls back gracefully)
    res = client.post("/customer/leads/lead-cust-1/briefing/refresh",
                      headers=headers)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["version"] == 1
    assert "who" in body["content"]

    res = client.get("/customer/leads/lead-cust-1/briefing", headers=headers)
    assert res.json()["briefing"]["version"] == 1


def test_signals(cust_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-cust-1", "org-cust-a", "admin")
    headers = _h(token, "org-cust-a")
    res = client.get("/customer/leads/lead-cust-1/signals", headers=headers)
    assert res.status_code == 200
    assert isinstance(res.json()["signals"], list)
