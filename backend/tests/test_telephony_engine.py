"""Tests for the carrier-independent telephony engine."""
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.telephony.models import CallBlocklist, CallRecord, TelephonySetting
from app.telephony.numbers import (
    destination_prefix, inspect_number, is_valid_number, normalize_e164,
)
from app.telephony.policy import can_transition, is_terminal
from app.telephony.providers.simulator import SimulatorAdapter


# ---------------------------------------------------------------- numbers --

def test_e164_normalization():
    assert normalize_e164("+1 (555) 010-2233") == "+15550102233"
    assert normalize_e164("15550102233", "US") == "+15550102233"
    assert normalize_e164("+91 98765 43210") == "+919876543210"
    with pytest.raises(ValueError):
        normalize_e164("not-a-number")
    with pytest.raises(ValueError):
        normalize_e164("")


def test_number_inspect_and_prefix():
    info = inspect_number("+15550102233")
    assert info.e164 == "+15550102233"
    assert info.country_calling_code == "+1"
    assert info.is_valid
    assert destination_prefix("+15550102233") == "+1"
    assert destination_prefix("+442071234567") == "+44"
    assert is_valid_number("+15550102233")
    assert not is_valid_number("123")


def test_state_machine():
    assert can_transition("created", "validating")
    assert can_transition("ringing", "in_progress")
    assert not can_transition("completed", "ringing")
    assert is_terminal("completed") and is_terminal("failed")
    assert not is_terminal("in_progress")


# ----------------------------------------------------------------- fixture -

@pytest.fixture
def tel_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "telephony_simulator_enabled", True)
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "telephony_webhook_base_url",
                        "http://testserver")
    engine = create_engine(f"sqlite:///{tmp_path / 'tel.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    with factory() as session:
        org = Organization(id="org-tel-a", name="Tel Org A", slug="tel-a",
                           plan="pro")
        org_b = Organization(id="org-tel-b", name="Tel Org B", slug="tel-b",
                             plan="pro")
        user = User(id="user-tel-1", email="agent@tel.com",
                    hashed_password=hash_password("password123"),
                    full_name="Tel Agent")
        mem = OrganizationMember(organization_id=org.id, user_id=user.id,
                                 role="admin", status="active")
        mem_b = OrganizationMember(organization_id=org_b.id, user_id=user.id,
                                   role="admin", status="active")
        ts = TelephonySetting(
            organization_id=org.id, provider="simulator",
            phone_number="+15550100001", is_active=True,
            auto_record=False, auto_transcribe=False)
        ts_b = TelephonySetting(
            organization_id=org_b.id, provider="mock",
            phone_number="+15550100009", is_active=True,
            auto_record=False, auto_transcribe=False)
        session.add_all([org, org_b, user, mem, mem_b, ts, ts_b])
        session.commit()
    yield factory
    app.dependency_overrides.pop(get_db, None)


def _headers(token, org_id):
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


# ------------------------------------------------------------- engine flow --

def test_simulator_outbound_call_lifecycle(tel_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-tel-1", "org-tel-a", "admin")
    headers = _headers(token, "org-tel-a")

    res = client.post("/telephony/calls", headers=headers,
                      json={"to_number": "+1 (555) 123-4567"})
    assert res.status_code == 201, res.text
    call = res.json()
    assert call["status"] == "ringing"
    assert call["provider"] == "simulator"
    assert call["simulated"] is True
    assert call["to_number"] == "+15551234567"
    assert call["provider_call_id"].startswith("simcall_")

    # Provider events drive the lifecycle.
    body = SimulatorAdapter.make_event(
        "org-tel-a", provider_call_id=call["provider_call_id"],
        event="answered", organization_id="org-tel-a",
        direction="outbound", duration_seconds=0)
    res = client.post("/telephony/webhooks/simulator", content=body,
                      headers={"Content-Type": "application/json"})
    assert res.status_code == 200, res.text

    body = SimulatorAdapter.make_event(
        "org-tel-a", provider_call_id=call["provider_call_id"],
        event="completed", organization_id="org-tel-a",
        duration_seconds=95, answered_seconds=90,
        hangup_cause="normal_clearing")
    res = client.post("/telephony/webhooks/simulator", content=body,
                      headers={"Content-Type": "application/json"})
    assert res.status_code == 200

    res = client.get(f"/telephony/calls", headers=headers)
    calls = res.json()
    assert len(calls) == 1
    assert calls[0]["status"] == "completed"
    assert calls[0]["ended_at"] is not None


def test_webhook_event_idempotency(tel_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-tel-1", "org-tel-a", "admin")
    headers = _headers(token, "org-tel-a")

    res = client.post("/telephony/calls", headers=headers,
                      json={"to_number": "+15551230000"})
    call = res.json()
    body = SimulatorAdapter.make_event(
        "org-tel-a", provider_call_id=call["provider_call_id"],
        event="completed", organization_id="org-tel-a",
        event_id="evt-dup-1", duration_seconds=30)
    for _ in range(2):
        res = client.post("/telephony/webhooks/simulator", content=body,
                          headers={"Content-Type": "application/json"})
        assert res.status_code == 200
    with tel_db() as session:
        events = session.query(
            __import__("app.telephony.models", fromlist=["CallEvent"]).CallEvent
        ).filter_by(provider="simulator").all()
        # Exactly one processed event row for evt-dup-1 (transition rows are
        # separate; dedupe is on provider_event_id for carrier events).
        carrier_events = [e for e in events
                          if e.provider_event_id == "evt-dup-1"]
        assert len(carrier_events) == 1


def test_webhook_rejects_bad_signature(tel_db):
    client = TestClient(app)
    body = json.dumps({
        "provider_call_id": "simcall_x", "event": "completed",
        "organization_id": "org-tel-a", "simulator_token": "forged",
    }).encode()
    res = client.post("/telephony/webhooks/simulator", content=body,
                      headers={"Content-Type": "application/json"})
    assert res.status_code == 401


def test_policy_blocks_invalid_and_blocklisted(tel_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-tel-1", "org-tel-a", "admin")
    headers = _headers(token, "org-tel-a")

    res = client.post("/telephony/calls", headers=headers,
                      json={"to_number": "abc"})
    assert res.status_code == 422

    client.post("/telephony/blocklist", headers=headers,
                json={"phone_e164": "+15559990000", "reason": "dnc"})
    res = client.post("/telephony/calls", headers=headers,
                      json={"to_number": "+15559990000"})
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "number_blocked"


def test_cross_tenant_call_isolation(tel_db):
    client = TestClient(app)
    token_a, _, _ = create_access_token("user-tel-1", "org-tel-a", "admin")
    res = client.post("/telephony/calls",
                      headers=_headers(token_a, "org-tel-a"),
                      json={"to_number": "+15551234567"})
    call_id = res.json()["id"]

    token_b, _, _ = create_access_token("user-tel-1", "org-tel-b", "admin")
    res = client.post(f"/telephony/calls/{call_id}/hold",
                      headers=_headers(token_b, "org-tel-b"),
                      json={"on_hold": True})
    assert res.status_code == 404


def test_mock_provider_refuses_real_dial(tel_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-tel-1", "org-tel-b", "admin")
    res = client.post("/telephony/calls",
                      headers=_headers(token, "org-tel-b"),
                      json={"to_number": "+15551234567"})
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "provider_not_configured"


def test_providers_endpoint_and_verify(tel_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-tel-1", "org-tel-a", "admin")
    headers = _headers(token, "org-tel-a")
    res = client.get("/telephony/providers", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["configured_provider"] == "simulator"
    assert body["simulator_enabled"] is True
    names = {p["provider"] for p in body["providers"]}
    assert {"twilio", "vonage", "telnyx", "asterisk", "simulator"} <= names

    res = client.get("/telephony/providers/simulator/verify", headers=headers)
    assert res.status_code == 200
    assert res.json()["ok"] is True


def test_phone_number_registration_and_blocklist(tel_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-tel-1", "org-tel-a", "admin")
    headers = _headers(token, "org-tel-a")

    res = client.post("/telephony/numbers", headers=headers,
                      json={"e164": "+1 555 010 0001", "provider": "simulator"})
    assert res.status_code == 201, res.text
    num = res.json()
    assert num["e164"] == "+15550100001"

    # Duplicate rejected
    res = client.post("/telephony/numbers", headers=headers,
                      json={"e164": "+15550100001", "provider": "simulator"})
    assert res.status_code == 409

    # Caller ID not owned → rejected
    res = client.post("/telephony/calls", headers=headers,
                      json={"to_number": "+15551234567",
                            "from_number": "+442071234567"})
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "caller_id_not_owned"

    # Owned caller ID works
    res = client.post("/telephony/calls", headers=headers,
                      json={"to_number": "+15551234567",
                            "from_number": "+15550100001"})
    assert res.status_code == 201


def test_sip_trunk_creation_validates(tel_db):
    client = TestClient(app)
    token, _, _ = create_access_token("user-tel-1", "org-tel-a", "admin")
    headers = _headers(token, "org-tel-a")
    res = client.post("/telephony/trunks", headers=headers, json={
        "name": "Carrier SIP", "host": "sip.carrier.example.com",
        "port": 5060, "transport": "tls", "auth_type": "register",
        "username": "insightpilots", "password": "secret",
        "caller_ids": ["+15550100001"], "allowed_prefixes": ["+1"],
        "max_channels": 4})
    assert res.status_code == 201, res.text
    assert res.json()["provisioning"] == "pending_engine_sync"

    res = client.post("/telephony/trunks", headers=headers, json={
        "name": "Bad", "host": "http://evil.example.com"})
    assert res.status_code == 422
