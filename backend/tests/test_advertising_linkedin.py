"""LinkedIn Marketing API connector tests (advertising module)."""

import hashlib
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.advertising.models import AdCampaign, CapturedSubmission, LeadCaptureForm
from app.advertising.providers import LinkedInAdsClient
from app.database import Base, get_db
from app.main import app
from app.models import Lead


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


def register(client, email: str, organization_name: str) -> dict:
    res = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "Password12345!",
            "full_name": email.split("@")[0].title(),
            "organization_name": organization_name,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def add_read_only_member(client, owner: dict, email: str) -> dict:
    invite = client.post(
        "/organizations/members/invite",
        headers=auth(owner["access_token"]),
        json={"email": email, "role": "read_only"},
    )
    assert invite.status_code == 201, invite.text
    token = invite.json()["invite_url"].split("/invite/")[-1]
    accept = client.post(
        "/public/invitations/accept",
        json={"token": token, "full_name": "Viewer", "password": "ViewerPassword123!"},
    )
    assert accept.status_code in (200, 201), accept.text
    login = client.post(
        "/auth/login", json={"email": email, "password": "ViewerPassword123!"}
    )
    assert login.status_code == 200, login.text
    return login.json()


def create_linkedin_connection(client, owner: dict, **overrides) -> dict:
    payload = {
        "provider": "linkedin",
        "external_account_id": "123456789",
        "account_name": "LinkedIn India",
        "access_token": "linkedin-token-value",
        "refresh_token": "linkedin-refresh-value",
    }
    payload.update(overrides)
    res = client.post(
        "/advertising/connections", headers=auth(owner["access_token"]), json=payload
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_provider_catalog_lists_linkedin_with_honest_limits(client):
    owner = register(client, "li-catalog@alpha.com", "Alpha Li")
    res = client.get("/advertising/providers", headers=auth(owner["access_token"]))
    assert res.status_code == 200
    catalog = {row["provider"]: row for row in res.json()}
    linkedin = catalog["linkedin"]
    assert "campaign_reporting" in linkedin["capabilities"]
    assert "lead_gen_forms" in linkedin["capabilities"]
    assert "conversion_events" in linkedin["capabilities"]
    assert linkedin["writes_supported"] is False
    notes = " ".join(linkedin["requires"]).lower()
    assert "sales navigator" in notes
    assert "inbox" in notes


def test_linkedin_connection_is_encrypted_and_disconnect_clears_token(client, test_db):
    owner = register(client, "li-conn@alpha.com", "Alpha Li Conn")
    connection = create_linkedin_connection(client, owner)
    assert connection["has_credentials"] is True
    assert connection["status"] == "connected"
    assert "linkedin-token-value" not in json.dumps(connection)

    session = test_db()
    try:
        from app.advertising.models import AdConnection

        stored = session.get(AdConnection, connection["id"])
        assert stored.access_token_encrypted is not None
        assert b"linkedin-token-value" not in stored.access_token_encrypted
    finally:
        session.close()

    disconnected = client.delete(
        f"/advertising/connections/{connection['id']}",
        headers=auth(owner["access_token"]),
    )
    assert disconnected.status_code == 200
    assert disconnected.json()["status"] == "disconnected"
    assert disconnected.json()["has_credentials"] is False


def test_linkedin_sync_pulls_campaigns_and_daily_metrics(client, test_db, monkeypatch):
    owner = register(client, "li-sync@alpha.com", "Alpha Li Sync")
    connection = create_linkedin_connection(client, owner)

    def fake_campaigns(self, account_id):
        assert account_id == "123456789"
        return [
            {
                "external_id": "9001",
                "name": "Q4 Pipeline",
                "status": "ACTIVE",
                "objective": "LEAD_GENERATION",
                "currency": "INR",
                "daily_budget_cents": 500000,
            }
        ]

    def fake_insights(self, account_id, since, until, campaign_ids=None):
        assert campaign_ids == ["9001"]
        return [
            {
                "campaign_external_id": "9001",
                "metric_date": "2026-11-02",
                "spend_cents": 120000,
                "impressions": 8000,
                "clicks": 240,
                "leads": 12,
                "conversions": 4,
            }
        ]

    monkeypatch.setattr(LinkedInAdsClient, "fetch_campaigns", fake_campaigns)
    monkeypatch.setattr(LinkedInAdsClient, "fetch_daily_insights", fake_insights)

    res = client.post(
        f"/advertising/connections/{connection['id']}/sync",
        headers=auth(owner["access_token"]),
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["created"] == 1
    assert body["metrics"] == 1

    campaigns = client.get(
        "/advertising/campaigns", headers=auth(owner["access_token"])
    ).json()
    assert campaigns[0]["provider"] == "linkedin"
    assert campaigns[0]["spend_cents"] == 120000
    assert campaigns[0]["provider_leads"] == 12

    session = test_db()
    try:
        stored = session.scalar(select(AdCampaign).where(AdCampaign.external_id == "9001"))
        assert stored is not None
        assert stored.clicks == 240
    finally:
        session.close()


def test_linkedin_lead_sync_creates_lead_once(client, test_db, monkeypatch):
    owner = register(client, "li-leads@alpha.com", "Alpha Li Leads")
    connection = create_linkedin_connection(client, owner)

    def fake_responses(self, account_id, since, until):
        return [
            {
                "id": "resp-1",
                "submittedAt": 1730000000000,
                "leadForm": "urn:li:leadForm:7788",
                "campaign": "urn:li:sponsoredCampaign:9001",
                "formResponse": {
                    "answers": [
                        {"questionType": "FIRST_NAME", "response": {"text": "Asha"}},
                        {"questionType": "LAST_NAME", "response": {"text": "Kulkarni"}},
                        {"questionType": "EMAIL", "response": {"text": "Asha@Example.com"}},
                        {"questionType": "PHONE_NUMBER", "response": {"text": "+919812345678"}},
                        {"questionType": "COMPANY_NAME", "response": {"text": "Asha Logistics"}},
                        {"questionType": "JOB_TITLE", "response": {"text": "VP Operations"}},
                        {"questionType": "BUDGET_TIMELINE", "response": {"text": "This quarter"}},
                    ]
                },
            }
        ]

    monkeypatch.setattr(LinkedInAdsClient, "fetch_lead_form_responses", fake_responses)

    first = client.post(
        f"/advertising/connections/{connection['id']}/sync-leads",
        headers=auth(owner["access_token"]),
    )
    assert first.status_code == 200, first.text
    assert first.json() == {"fetched": 1, "accepted": 1, "duplicates": 0, "rejected": 0}

    second = client.post(
        f"/advertising/connections/{connection['id']}/sync-leads",
        headers=auth(owner["access_token"]),
    )
    assert second.status_code == 200, second.text
    assert second.json() == {"fetched": 1, "accepted": 0, "duplicates": 1, "rejected": 0}

    session = test_db()
    try:
        leads = session.scalars(select(Lead).where(Lead.email == "asha@example.com")).all()
        assert len(leads) == 1
        assert leads[0].company_name == "Asha Logistics"
        assert leads[0].designation == "VP Operations"
        assert leads[0].source == "linkedin_lead_gen"
        submissions = session.scalars(
            select(CapturedSubmission).where(CapturedSubmission.provider == "linkedin")
        ).all()
        assert len(submissions) == 1
        assert submissions[0].status == "accepted"
        assert submissions[0].provider_form_id == "7788"
        forms = session.scalars(
            select(LeadCaptureForm).where(LeadCaptureForm.provider == "linkedin")
        ).all()
        assert len(forms) == 1
        assert forms[0].provider_form_id == "7788"
    finally:
        session.close()


def test_linkedin_lead_sync_without_token_reports_external_requirement(client):
    owner = register(client, "li-notoken@alpha.com", "Alpha Li NoToken")
    connection = create_linkedin_connection(client, owner, access_token=None)
    assert connection["status"] == "pending_credentials"

    res = client.post(
        f"/advertising/connections/{connection['id']}/sync-leads",
        headers=auth(owner["access_token"]),
    )
    assert res.status_code == 409
    assert "token" in res.json()["detail"].lower()


def test_linkedin_conversion_event_hashes_email_and_requires_manager(
    client, monkeypatch
):
    owner = register(client, "li-conv@alpha.com", "Alpha Li Conv")
    connection = create_linkedin_connection(client, owner)
    captured: dict = {}

    def fake_send(self, body):
        captured.update(body)
        return {"id": "conv-evt-1"}

    monkeypatch.setattr(LinkedInAdsClient, "send_conversion_event", fake_send)

    res = client.post(
        f"/advertising/connections/{connection['id']}/conversions",
        headers=auth(owner["access_token"]),
        json={
            "conversion_urn": "urn:li:conversion:112233",
            "email": "Buyer@Example.com",
            "event_id": "evt-1",
            "value_cents": 125000,
            "currency": "inr",
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["sent"] is True
    assert captured["conversion"] == "urn:li:conversion:112233"
    assert captured["eventId"] == "evt-1"
    assert captured["conversionValue"] == {"amount": "1250.00", "currencyCode": "INR"}
    user_ids = captured["user"]["userIds"]
    assert user_ids[0]["idType"] == "EMAIL"
    assert user_ids[0]["idValue"] == hashlib.sha256(b"buyer@example.com").hexdigest()

    viewer = add_read_only_member(client, owner, "li-viewer@alpha.com")
    forbidden = client.post(
        f"/advertising/connections/{connection['id']}/conversions",
        headers=auth(viewer["access_token"]),
        json={"conversion_urn": "urn:li:conversion:112233", "email": "buyer@example.com"},
    )
    assert forbidden.status_code == 403
