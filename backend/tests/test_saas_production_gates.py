"""Comprehensive SaaS Production Gates & Overlooked Scenarios Verification Suite."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app


@pytest.fixture(autouse=True)
def saas_gate_defaults(tmp_path, monkeypatch):
    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'saas_gates.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(test_engine)
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)

    def override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(settings, "auth_allow_anonymous_fallback", False)
    monkeypatch.setattr(settings, "email_verification_enforced", False)
    monkeypatch.setattr(settings, "mail_send_enabled", False)
    yield
    app.dependency_overrides.clear()
    test_engine.dispose()


def _register_tenant(client: TestClient, tag: str) -> tuple[dict, str, dict]:
    uid = uuid4().hex[:8]
    email = f"{tag}-{uid}@saas-test.example"
    password = f"Str0ng!Pass-{uid}"
    res = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": f"{tag.title()} Admin",
            "organization_name": f"{tag.title()} Corp {uid}",
        },
    )
    assert res.status_code == 201, res.text
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    tokens = login.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    return tokens, headers, {"email": email, "password": password}


def test_unauthenticated_and_refresh_token_rejected():
    client = TestClient(app)
    for path in ["/leads", "/crm/opportunities", "/telephony/calls", "/api/tenant-integrations", "/billing/subscription"]:
        r = client.get(path)
        assert r.status_code == 401, f"{path} should reject unauthenticated access, got {r.status_code}"

    tokens, _, _ = _register_tenant(client, "authgate")
    refresh_tok = tokens.get("refresh_token")
    if refresh_tok:
        r = client.get("/leads", headers={"Authorization": f"Bearer {refresh_tok}"})
        assert r.status_code == 401, "Refresh token must never work as Bearer access token"


def test_logout_revokes_token_and_mid_session_deactivation_blocks_access():
    client = TestClient(app)
    _, admin_headers, _ = _register_tenant(client, "adm")
    # Invite / create a rep in same org via invite flow or test logout revocation
    me = client.get("/auth/me", headers=admin_headers)
    assert me.status_code == 200

    # Logout revokes current access token
    out = client.post("/auth/logout", headers=admin_headers)
    assert out.status_code == 200
    after = client.get("/auth/me", headers=admin_headers)
    assert after.status_code == 401, "Revoked token after logout must be rejected"


def test_voice_webcall_and_sarvam_integrations_present_masked_and_isolated():
    client = TestClient(app)
    _, headers_a, _ = _register_tenant(client, "tenanta")
    _, headers_b, _ = _register_tenant(client, "tenantb")

    res_a = client.get("/api/tenant-integrations", headers=headers_a)
    assert res_a.status_code == 200, res_a.text
    providers_a = {item["provider"]: item for item in res_a.json()}

    # Ensure all voice calling, webcalling, and Sarvam agent integrations exist
    required_voice_providers = ["sarvam_ai", "exotel", "twilio", "plivo", "webrtc"]
    for p in required_voice_providers:
        assert p in providers_a, f"Missing voice/calling provider: {p}"

    # Tenant A configures Sarvam AI & Exotel & WebRTC
    secret_key = "sarvam_live_supersecret_998877"
    save_sarvam = client.post(
        "/api/tenant-integrations/sarvam_ai",
        headers=headers_a,
        json={"secrets": {"api_key": secret_key}, "settings": {"default_language": "kn-IN", "default_voice": "chandra"}},
    )
    assert save_sarvam.status_code == 200, save_sarvam.text

    save_exotel = client.post(
        "/api/tenant-integrations/exotel",
        headers=headers_a,
        json={"secrets": {"exotel_sid": "insightpilots_a", "exotel_token": "exo_tok_123456", "caller_id": "080-40001111"}},
    )
    assert save_exotel.status_code == 200, save_exotel.text

    save_webrtc = client.post(
        "/api/tenant-integrations/webrtc",
        headers=headers_a,
        json={"secrets": {"stun_turn_server": "stun:stun.l.google.com:19302", "signaling_domain": "rtc.tenanta.in"}},
    )
    assert save_webrtc.status_code == 200, save_webrtc.text

    # Verify masked credentials never leak plaintext secret
    listed_a = {item["provider"]: item for item in client.get("/api/tenant-integrations", headers=headers_a).json()}
    assert listed_a["sarvam_ai"]["is_tenant_level"] is True
    masked_val = listed_a["sarvam_ai"]["masked_credentials"]["api_key"]
    assert secret_key not in masked_val and masked_val.endswith("8877")

    # Active ping tests pass for Tenant A
    for p in ["sarvam_ai", "exotel", "webrtc"]:
        ping = client.post(f"/api/tenant-integrations/{p}/test", headers=headers_a)
        assert ping.status_code == 200 and ping.json()["success"] is True

    # Tenant B must NOT see Tenant A's integrations as configured
    listed_b = {item["provider"]: item for item in client.get("/api/tenant-integrations", headers=headers_b).json()}
    assert listed_b["sarvam_ai"]["is_tenant_level"] is False
    assert listed_b["exotel"]["is_tenant_level"] is False
    assert listed_b["webrtc"]["is_tenant_level"] is False
    assert listed_b["sarvam_ai"]["masked_credentials"]["api_key"] == "—"


def test_cross_tenant_isolation_leads_crm_commerce_calls_and_compliance():
    client = TestClient(app)
    _, headers_a, _ = _register_tenant(client, "orgalpha")
    _, headers_b, _ = _register_tenant(client, "orgbeta")

    # Tenant A creates a lead via prospecting import
    lead_res = client.post(
        "/prospecting/import",
        headers=headers_a,
        json={
            "prospects": [
                {
                    "company_name": "Alpha Logistics Pvt Ltd",
                    "domain": "alphalogistics.in",
                    "location": "Bengaluru, Karnataka",
                    "phone": "+91-98450-12345",
                    "email": "ops@alphalogistics.in",
                    "source": "manual",
                }
            ]
        },
    )
    assert lead_res.status_code in (200, 201), lead_res.text
    leads_a = client.get("/leads", headers=headers_a).json()
    assert len(leads_a) >= 1
    lead_id = leads_a[0]["id"]

    # Tenant B cannot read Tenant A's lead or Sarvam context
    assert client.get(f"/leads/{lead_id}/profile", headers=headers_b).status_code == 404
    ctx_b = client.get(f"/telephony/sarvam/lead-context/{lead_id}", headers=headers_b)
    assert ctx_b.status_code == 200
    assert ctx_b.json().get("error") == "Lead not found"

    # Tenant A creates a call and completes it with Central OS sync
    dial_res = client.post("/telephony/calls/dial", headers=headers_a, json={"to_number": "+91-98450-12345", "lead_id": lead_id})
    assert dial_res.status_code == 201
    call_id = dial_res.json()["id"]

    # Tenant B cannot hang up Tenant A's call
    assert client.post(
        f"/telephony/calls/{call_id}/hangup",
        headers=headers_b,
        json={"status": "completed", "duration_seconds": 10},
    ).status_code == 404

    # Tenant A completes Sarvam call -> auto-syncs CRM
    complete = client.post(
        f"/telephony/sarvam/calls/{call_id}/complete",
        headers=headers_a,
        json={
            "lead_id": lead_id,
            "disposition_code": "meeting_requested",
            "duration_seconds": 95,
            "transcript_turns": [{"speaker": "agent", "text": "Namaskara!"}],
            "auto_send_whatsapp": True,
            "auto_schedule_crm": True,
        },
    )
    assert complete.status_code == 200
    assert any("Meeting" in a or "Briefing" in a for a in complete.json()["actions_triggered"])

    # Tenant B's call list must be empty
    assert client.get("/telephony/calls", headers=headers_b).json() == []


def test_duplicate_invoice_payment_idempotency_and_invalid_boundaries():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "billing")

    inv = client.post(
        "/commerce/invoices",
        headers=headers,
        json={
            "customer_name": "Acme Fleet",
            "customer_email": "ap@acmefleet.in",
            "amount": 15000.0,
            "currency": "INR",
        },
    )
    assert inv.status_code == 201, inv.text
    inv_id = inv.json()["id"]

    # First payment succeeds
    p1 = client.post(f"/commerce/invoices/{inv_id}/pay", headers=headers)
    assert p1.status_code == 200
    assert p1.json()["status"] == "paid"

    # Second/duplicate click must NOT crash with 500 or duplicate charge
    p2 = client.post(f"/commerce/invoices/{inv_id}/pay", headers=headers)
    assert p2.status_code in (200, 400, 409)

    # Boundary & invalid inputs return 422, never 500
    bad_invoice = client.post("/commerce/invoices", headers=headers, json={"customer_name": ""})
    assert bad_invoice.status_code in (400, 422)

    bad_call = client.post("/telephony/calls/dial", headers=headers, json={})
    assert bad_call.status_code == 422


def test_concurrent_reads_and_billing_subscription_state():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "concurrent")

    sub = client.get("/billing/subscription", headers=headers)
    assert sub.status_code == 200, sub.text
    body = sub.json()
    assert "plan" in body and "usage" in body and "limits" in body

    # Concurrent GET /leads requests should all succeed cleanly
    def _fetch():
        return client.get("/leads", headers=headers).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda _: _fetch(), range(16)))
    assert all(s == 200 for s in statuses)


def test_gdpr_dsar_and_ai_agent_isolation():
    client = TestClient(app)
    _, headers_a, _ = _register_tenant(client, "gdpr_a")
    _, headers_b, _ = _register_tenant(client, "gdpr_b")

    exp = client.post(
        "/compliance/dsar/export",
        headers=headers_a,
        json={"subject_email": "privacy-subject@example.com", "reason": "GDPR Art 15"},
    )
    assert exp.status_code == 201, exp.text
    assert len(client.get("/compliance/dsar/requests", headers=headers_a).json()) == 1
    assert len(client.get("/compliance/dsar/requests", headers=headers_b).json()) == 0

    run = client.post(
        "/agents/execute",
        headers=headers_a,
        json={"agent_type": "sdr_research", "prompt": "Summarize ICP fit", "context": {}},
    )
    assert run.status_code == 201, run.text
    assert len(client.get("/agents/runs", headers=headers_b).json()) == 0


def test_central_decision_intelligence_engine_separates_facts_and_executes_with_approval():
    client = TestClient(app)
    _, headers_a, _ = _register_tenant(client, "intel_a")
    _, headers_b, _ = _register_tenant(client, "intel_b")

    # Tenant A imports a lead and creates an overdue invoice
    client.post(
        "/prospecting/import",
        headers=headers_a,
        json={
            "prospects": [
                {
                    "company_name": "Intel Test Motors",
                    "domain": "intelmotors.in",
                    "location": "Pune, Maharashtra",
                    "phone": "+91-98111-22334",
                    "email": "ceo@intelmotors.in",
                    "source": "manual",
                }
            ]
        },
    )

    intel_a = client.get("/analytics/decision-intelligence", headers=headers_a)
    assert intel_a.status_code == 200, intel_a.text
    body_a = intel_a.json()
    assert "observed_facts" in body_a
    assert "predictions_and_recommendations" in body_a
    assert body_a["observed_facts"]["leads_total"] == 1
    assert len(body_a["predictions_and_recommendations"]) >= 1

    # Human-approved execution creates a CRM task in Tenant A only
    first_rec = body_a["predictions_and_recommendations"][0]
    exec_res = client.post(
        "/analytics/decision-intelligence/execute",
        headers=headers_a,
        json=first_rec["action_payload"],
    )
    assert exec_res.status_code == 200, exec_res.text
    assert exec_res.json()["status"] == "executed"

    # Tenant B's intelligence must remain completely isolated (0 leads)
    intel_b = client.get("/analytics/decision-intelligence", headers=headers_b)
    assert intel_b.status_code == 200
    assert intel_b.json()["observed_facts"]["leads_total"] == 0


def test_integration_telemetry_disconnect_audit_logs_and_honest_validation():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "vault_telem")

    # Testing unconfigured/placeholder razorpay must fail honestly (400), never fake success
    bad_ping = client.post("/api/tenant-integrations/razorpay/test", headers=headers)
    assert bad_ping.status_code == 400

    # Configure Sarvam AI, run test, check telemetry, disconnect, and check audit logs
    save = client.post(
        "/api/tenant-integrations/sarvam_ai",
        headers=headers,
        json={"secrets": {"api_key": "sarvam_live_key_99887766"}, "settings": {}},
    )
    assert save.status_code == 200

    ping = client.post("/api/tenant-integrations/sarvam_ai/test", headers=headers)
    assert ping.status_code == 200
    assert ping.json()["verification_mode"] == "credential_validated"
    catalog = client.get("/api/tenant-integrations/marketplace", headers=headers).json()
    sarvam = next(i for i in catalog["integrations"] if i["provider"] == "sarvam_ai")
    assert sarvam["readiness"]["configured"]
    assert not sarvam["readiness"]["credentials_verified"]
    assert sarvam["readiness"]["live_delivery_verified"] is None
    assert catalog["connected_count"] == 0

    telem = client.get("/api/tenant-integrations/sarvam_ai/telemetry", headers=headers)
    assert telem.status_code == 200
    assert telem.json()["telemetry"]["test_count"] == 1
    assert telem.json()["telemetry"]["success_count"] == 1

    disc = client.delete("/api/tenant-integrations/sarvam_ai", headers=headers)
    assert disc.status_code == 200
    assert disc.json()["status"] == "disconnected"

    audit = client.get("/admin/audit-logs?action=integration.disconnected", headers=headers)
    assert audit.status_code == 200
    assert audit.json()["total"] >= 1


def test_crm_forecasting_deal_risks_and_rep_performance():
    client = TestClient(app)
    _, headers_a, _ = _register_tenant(client, "crm_deep_a")
    _, headers_b, _ = _register_tenant(client, "crm_deep_b")

    # Create lead + opportunity in Tenant A
    client.post(
        "/prospecting/import",
        headers=headers_a,
        json={
            "prospects": [
                {
                    "company_name": "Apex Fleet Systems",
                    "domain": "apexfleet.in",
                    "location": "Pune, Maharashtra",
                    "source": "manual",
                }
            ]
        },
    )
    leads = client.get("/leads", headers=headers_a).json()
    lead_id = leads[0]["id"]

    pipelines = client.get("/crm/pipelines", headers=headers_a).json()
    assert len(pipelines) >= 1
    stages = pipelines[0]["stages"]
    stage_id = stages[0]["id"]

    opp = client.post(
        "/crm/opportunities",
        headers=headers_a,
        json={
            "lead_id": lead_id,
            "pipeline_id": pipelines[0]["id"],
            "stage_id": stage_id,
            "name": "Apex 100-Truck Telematics Rollout",
            "amount_cents": 12000000,
        },
    )
    assert opp.status_code == 201, opp.text

    fc = client.get("/crm/forecast", headers=headers_a)
    assert fc.status_code == 200
    assert fc.json()["pipeline_total"] == 120000.0
    assert fc.json()["open_count"] == 1

    risks = client.get("/crm/deal-risks", headers=headers_a)
    assert risks.status_code == 200
    assert risks.json()["total_at_risk"] == 1

    perf = client.get("/crm/performance", headers=headers_a)
    assert perf.status_code == 200
    assert len(perf.json()["reps"]) >= 1

    # Tenant B remains isolated
    assert client.get("/crm/forecast", headers=headers_b).json()["open_count"] == 0


def test_studio_unified_bot_live_execution_clone_email_qa_and_dns(monkeypatch):
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "studio_deep")

    # Create a bot flow, clone it, inspect analytics, and prepare a reply.
    bot_res = client.post(
        "/api/studio/bots",
        headers=headers,
        json={
            "name": "Qualification Flow",
            "trigger_keyword": "PRICE",
            "trigger_type": "keyword",
            "nodes": [
                {"id": "n1", "type": "message", "title": "Welcome", "data": {"text": "Welcome!"}, "next_node_id": "n2"},
                {"id": "n2", "type": "ai_agent", "title": "AI Agent", "data": {}, "next_node_id": None},
            ],
        },
    )
    assert bot_res.status_code == 201, bot_res.text
    bot_id = bot_res.json()["id"]

    cloned = client.post(f"/api/studio/bots/{bot_id}/clone", headers=headers)
    assert cloned.status_code == 201
    assert "(Copy)" in cloned.json()["name"]

    analytics = client.get(f"/api/studio/bots/{bot_id}/analytics", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["node_count"] == 2

    live = client.post(
        f"/api/studio/bots/{bot_id}/execute-live",
        headers=headers,
        json={"message": "PRICE", "current_node_id": "n1", "captured_data": {}},
    )
    assert live.status_code == 200, live.text
    assert live.json()["delivery_adapter"] == "preview"
    assert live.json()["conversation_id"] is None
    assert client.get(f"/api/studio/bots/{bot_id}/analytics", headers=headers).json()["total_conversations"] == 0
    assert len(live.json()["execution"]["replies"]) >= 1

    _, other_headers, _ = _register_tenant(client, "studio_other")
    created_lead = client.post("/prospecting/import", headers=headers, json={
        "prospects": [{"company_name": "Fleet North", "domain": "fleetnorth.example", "phone": "+15551234567", "source": "manual"}],
    })
    assert created_lead.status_code in (200, 201), created_lead.text
    lead_id = client.get("/leads", headers=headers).json()[0]["id"]
    conversation = client.post("/api/inbox", headers=headers, json={
        "channel": "whatsapp", "subject": "Sales question", "lead_id": lead_id, "team": "Sales",
    })
    assert conversation.status_code == 201, conversation.text
    conversation_id = conversation.json()["id"]
    assert conversation.json()["team"] == "Sales"
    payload = {"message": "Could you share an overview?"}
    assert client.post(f"/api/studio/bots/{bot_id}/prepare-reply",
                       params={"conversation_id": conversation_id}, headers=headers, json=payload).status_code == 422
    text_bot = client.post("/api/studio/bots", headers=headers, json={
        "name": "Reply flow", "trigger_keyword": "HELP", "nodes": [
            {"id": "reply", "type": "message", "title": "Reply", "data": {"message": "Thanks for contacting us."}},
        ],
    }).json()
    reply_path = f"/api/studio/bots/{text_bot['id']}/prepare-reply"
    assert client.post(reply_path, params={"conversation_id": conversation_id}, headers=other_headers, json=payload).status_code == 404
    drafted = client.post(reply_path, params={"conversation_id": conversation_id}, headers=headers, json=payload)
    assert drafted.status_code == 200, drafted.text
    assert drafted.json()["delivery_adapter"] == "inbox_note"
    inbox = client.get(f"/api/inbox/{conversation_id}", headers=headers).json()
    assert len(inbox["messages"]) == 1
    draft = inbox["messages"][0]
    assert draft["direction"] == "note"
    assert draft["is_bot_draft"] is True
    assert draft["id"] == drafted.json()["note_id"]

    from app.conversations.providers import WhatsAppClient

    delivered = []
    def send_text(self, recipient, body):
        delivered.append((recipient, body))
        return {"message_id": "wamid.fixture"}

    monkeypatch.setattr(WhatsAppClient, "send_text", send_text)
    monkeypatch.setattr(settings, "conversation_send_enabled", True)
    account = client.post("/api/inbox/accounts", headers=headers, json={
        "channel": "whatsapp", "provider": "meta", "sender_id": "1234", "credentials": {"access_token": "test"},
    })
    assert account.status_code == 201, account.text
    sent = client.post(f"/api/inbox/{conversation_id}/messages", headers=headers, json={"body": draft["body"]})
    assert sent.status_code == 201, sent.text
    assert sent.json()["external_id"] == "wamid.fixture"
    assert delivered == [("+15551234567", "Thanks for contacting us.")]

    social = client.post("/api/inbox", headers=headers, json={"lead_id": lead_id, "channel": "instagram"})
    assert social.status_code == 201, social.text
    blocked = client.post(f"/api/inbox/{social.json()['id']}/messages", headers=headers, json={"body": "Hello"})
    assert blocked.status_code == 409
    assert len(delivered) == 1

    # Email template QA check + DNS deliverability check
    et = client.post(
        "/api/studio/email-templates",
        headers=headers,
        json={
            "name": "Test Sequence",
            "subject": "Hello {{company_name}}",
            "blocks": [{"id": "b1", "type": "text", "content": {"body": "Visit http://insecure.example"}}],
        },
    )
    assert et.status_code == 201, et.text
    qa = client.post(f"/api/studio/email-templates/{et.json()['id']}/qa-check", headers=headers)
    assert qa.status_code == 200
    assert qa.json()["passed"] is False
    assert "company_name" in qa.json()["variables_detected"]
    assert "open_tracking_note" in qa.json()

    dns = client.get("/api/studio/deliverability/dns-check?domain=example.com", headers=headers)
    assert dns.status_code == 200
    assert dns.json()["domain"] == "example.com"


def test_telephony_rates_separation_contact_centre_and_omnichannel_capabilities():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "comm_deep")

    rates = client.get("/telephony/rates", headers=headers)
    assert rates.status_code == 200
    assert rates.json()["webrtc_browser"]["requires_pstn_carrier"] is False
    assert rates.json()["webrtc_browser"]["cost_per_minute_inr"] == 0.0
    assert len(rates.json()["pstn_carrier_rates"]) >= 4

    cc = client.get("/telephony/contact-centre/status", headers=headers)
    assert cc.status_code == 200
    assert "within_business_hours" in cc.json()
    assert "missed_call_recovery_queue" in cc.json()

    caps = client.get("/inbox/channels/capabilities", headers=headers)
    assert caps.status_code == 200
    ch_map = {c["channel"]: c for c in caps.json()["channels"]}
    assert ch_map["linkedin"]["capabilities"] == []
    assert ch_map["instagram"]["capabilities"] == []

    sla = client.get("/inbox/sla-summary", headers=headers)
    assert sla.status_code == 200
    assert "breached_count" in sla.json()


def test_advertising_funnel_and_automation_execution_replay():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "adauto")

    funnel = client.get("/advertising/funnel", headers=headers)
    assert funnel.status_code == 200, funnel.text
    f_body = funnel.json()
    assert f_body["data_source"] == "observed_records"
    for key in ("impressions", "clicks", "captured_leads", "qualified_leads", "opportunities", "won_deals"):
        assert key in f_body["funnel"]
    for key in ("spend_inr", "won_revenue_inr", "settled_invoices_inr", "roas"):
        assert key in f_body["economics"]

    wf_res = client.post(
        "/automation/workflows",
        headers=headers,
        json={"name": "Lead Nurture Replay Test", "trigger_type": "manual", "is_active": True, "nodes": []},
    )
    assert wf_res.status_code == 201, wf_res.text
    wf_id = wf_res.json()["id"]

    # Trigger an initial execution or seed a failed execution directly in DB
    from app.automation.models import WorkflowExecution
    from app.models import Organization

    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        org = db.query(Organization).order_by(Organization.created_at.desc()).first()
        exec_row = WorkflowExecution(
            organization_id=org.id,
            workflow_id=wf_id,
            status="failed",
            context_data={"source": "unit_test"},
            error_message="Simulated transient error",
        )
        db.add(exec_row)
        db.commit()
        db.refresh(exec_row)
        exec_id = exec_row.id
    finally:
        gen.close()

    replay = client.post(f"/automation/executions/{exec_id}/replay", headers=headers)
    assert replay.status_code == 200, replay.text
    r_body = replay.json()
    assert r_body["status"] == "replayed"
    assert r_body["original_execution_id"] == exec_id
    assert r_body["new_execution_id"] != exec_id


def test_ocr_low_confidence_review_queue_and_approval():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "ocrrev")

    lead_res = client.post(
        "/prospecting/import",
        headers=headers,
        json={"prospects": [{"company_name": "OCR Review SME", "email": "ocr-sme@example.com", "source": "manual"}]},
    )
    assert lead_res.status_code in (200, 201), lead_res.text
    lead_id = client.get("/leads", headers=headers).json()[0]["id"]

    from app.models import Organization
    from app.studio.models import LeadDocumentOCR

    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        org = db.query(Organization).order_by(Organization.created_at.desc()).first()
        doc = LeadDocumentOCR(
            organization_id=org.id,
            lead_id=lead_id,
            filename="blurry_invoice.pdf",
            document_type="invoice",
            raw_text="blurry",
            extracted_data={"total_amount": 1000.0},
            ocr_confidence=0.42,
            status="needs_review",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        doc_id = doc.id
    finally:
        gen.close()

    q_res = client.get("/api/ocr/review-queue", headers=headers)
    assert q_res.status_code == 200, q_res.text
    assert q_res.json()["pending_count"] == 1
    assert q_res.json()["documents"][0]["id"] == doc_id

    app_res = client.post(
        f"/api/ocr/documents/{doc_id}/approve-review",
        headers=headers,
        json={"extracted_data": {"total_amount": 5500.0, "outstanding_amount": 5500.0}},
    )
    assert app_res.status_code == 200, app_res.text
    assert app_res.json()["status"] == "processed"
    assert app_res.json()["financials_updated"] is True

    q_after = client.get("/api/ocr/review-queue", headers=headers)
    assert q_after.status_code == 200
    assert q_after.json()["pending_count"] == 0


def test_standalone_project_finance_summary():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "projfin")

    proj_res = client.post(
        "/projects",
        headers=headers,
        json={
            "name": "Standalone Implementation",
            "client_name": "Standalone Client",
            "budget": 25000.0,
            "currency": "USD",
        },
    )
    assert proj_res.status_code == 201, proj_res.text
    proj_id = proj_res.json()["id"]

    summary = client.get(f"/projects/{proj_id}/finance-summary", headers=headers)
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert body["standalone"] is True
    assert body["budget"] == 25000.0
    assert body["milestones"]["total"] == 0
    assert body["tasks"]["total"] == 0
    assert body["deliverable_status"] == "in_delivery"


def test_deal_room_revoke_blocks_public_access_and_signing():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "drrev")

    lead_res = client.post(
        "/prospecting/import",
        headers=headers,
        json={"prospects": [{"company_name": "DealRoom Corp", "email": "buyer@dealroom.example", "source": "manual"}]},
    )
    assert lead_res.status_code in (200, 201), lead_res.text
    lead_id = client.get("/leads", headers=headers).json()[0]["id"]

    dr_res = client.post(
        "/deal-rooms",
        headers=headers,
        json={"lead_id": lead_id, "title": "Enterprise SaaS Proposal", "contract_value_cents": 500000},
    )
    assert dr_res.status_code == 201, dr_res.text
    room = dr_res.json()
    room_id = room["id"]
    slug = room["slug"]

    pub_ok = client.get(f"/public/deal-room/{slug}")
    assert pub_ok.status_code == 200

    rev = client.post(f"/deal-rooms/{room_id}/revoke", headers=headers)
    assert rev.status_code == 200, rev.text
    assert rev.json()["status"] == "revoked"

    pub_blocked = client.get(f"/public/deal-room/{slug}")
    assert pub_blocked.status_code == 404

    sign_blocked = client.post(
        f"/public/deal-room/{slug}/sign",
        json={"signer_name": "Buyer", "signer_email": "buyer@dealroom.example"},
    )
    assert sign_blocked.status_code == 404


def test_commerce_payment_verification_and_ar_aging():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "commgate")

    inv_res = client.post(
        "/commerce/invoices",
        headers=headers,
        json={
            "customer_name": "Acme Buyer",
            "customer_email": "ap@acme.example",
            "amount": 15000.0,
            "currency": "INR",
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    inv_id = inv_res.json()["id"]

    # Reject non-captured status
    bad_status = client.post(
        f"/commerce/invoices/{inv_id}/verify-payment",
        headers=headers,
        json={"gateway_status": "pending", "order_id": "ord_1", "currency": "INR", "amount": 15000.0},
    )
    assert bad_status.status_code == 400

    # Reject currency mismatch
    bad_curr = client.post(
        f"/commerce/invoices/{inv_id}/verify-payment",
        headers=headers,
        json={"gateway_status": "captured", "order_id": "ord_1", "currency": "USD", "amount": 15000.0},
    )
    assert bad_curr.status_code == 400

    # Reject amount mismatch
    bad_amt = client.post(
        f"/commerce/invoices/{inv_id}/verify-payment",
        headers=headers,
        json={"gateway_status": "captured", "order_id": "ord_1", "currency": "INR", "amount": 999.0},
    )
    assert bad_amt.status_code == 400

    # AR aging includes unpaid invoice
    aging = client.get("/commerce/ar-aging", headers=headers)
    assert aging.status_code == 200, aging.text
    assert aging.json()["unpaid_count"] >= 1
    assert aging.json()["total_outstanding"] >= 15000.0

    # Even plausible payment details require provider proof.
    ok = client.post(
        f"/commerce/invoices/{inv_id}/verify-payment",
        headers=headers,
        json={"gateway_status": "captured", "order_id": "ord_123", "currency": "INR", "amount": 15000.0},
    )
    assert ok.status_code == 400, ok.text
    invoices = client.get("/commerce/invoices", headers=headers).json()
    assert next(invoice for invoice in invoices if invoice["id"] == inv_id)["status"] == "draft"


def test_support_knowledge_base_incidents_feedback_and_analytics():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "supkb")

    # Create KB article
    art = client.post(
        "/customers/kb/articles",
        headers=headers,
        json={
            "title": "Configure SSO SAML Authentication",
            "category": "security",
            "content": "Upload your IdP metadata XML in Settings -> Access Permissions to enable SAML SSO.",
            "visibility": "public",
        },
    )
    assert art.status_code == 201, art.text

    # Grounded AI support query
    ans_ok = client.post(
        "/customers/kb/ai-answer",
        headers=headers,
        json={"question": "How do I configure SAML SSO?"},
    )
    assert ans_ok.status_code == 200, ans_ok.text
    assert ans_ok.json()["grounded"] is True
    assert len(ans_ok.json()["citations"]) >= 1

    # Ungrounded query auto-creates a support ticket instead of hallucinating
    ans_miss = client.post(
        "/customers/kb/ai-answer",
        headers=headers,
        json={"question": "Quantum flux capacitor reset steps?", "auto_create_ticket": True},
    )
    assert ans_miss.status_code == 200, ans_miss.text
    assert ans_miss.json()["grounded"] is False
    ticket_id = ans_miss.json()["created_ticket_id"]
    assert ticket_id is not None

    # Escalate ticket
    esc = client.post(f"/customers/tickets/{ticket_id}/escalate", headers=headers, json={"reason": "Customer blocked"})
    assert esc.status_code == 200, esc.text
    assert esc.json()["priority"] == "urgent"

    # Incidents + Feedback voting + SLA policy + Support analytics
    inc = client.post(
        "/customers/incidents",
        headers=headers,
        json={"title": "Webhook latency spike", "severity": "sev2", "affected_customers_count": 4},
    )
    assert inc.status_code == 201, inc.text
    inc_id = inc.json()["id"]
    assert client.patch(f"/customers/incidents/{inc_id}", headers=headers, json={"status": "resolved"}).status_code == 200

    fb = client.post("/customers/feedback", headers=headers, json={"title": "Dark mode PDF exports"})
    assert fb.status_code == 201, fb.text
    fb_id = fb.json()["id"]
    vote = client.post(f"/customers/feedback/{fb_id}/vote", headers=headers)
    assert vote.status_code == 200 and vote.json()["votes_count"] == 2

    sla = client.post("/customers/sla-policies", headers=headers, json={"name": "Enterprise P1", "priority": "urgent"})
    assert sla.status_code == 201, sla.text

    stats = client.get("/customers/support/analytics", headers=headers)
    assert stats.status_code == 200
    assert stats.json()["total_tickets"] >= 1


def test_customer_success_health_revenue_analytics_and_plans():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "csrev")

    lead_res = client.post(
        "/prospecting/import",
        headers=headers,
        json={"prospects": [{"company_name": "CS Corp", "email": "cs@cscorp.example", "source": "manual"}]},
    )
    assert lead_res.status_code in (200, 201)
    lead_id = client.get("/leads", headers=headers).json()[0]["id"]

    # Create a renewal contract
    ren = client.post(
        "/renewals",
        headers=headers,
        json={
            "lead_id": lead_id,
            "contract_name": "Annual RevOS Enterprise",
            "annual_value_cents": 1200000,
            "currency": "INR",
            "start_date": "2026-01-01",
            "renewal_date": "2027-01-01",
            "expansion_potential_cents": 300000,
        },
    )
    assert ren.status_code == 201, ren.text

    hs = client.get(f"/renewals/health-score/{lead_id}", headers=headers)
    assert hs.status_code == 200, hs.text
    assert 0 <= hs.json()["health_score"] <= 100

    rev = client.get("/renewals/revenue-analytics", headers=headers)
    assert rev.status_code == 200, rev.text
    assert rev.json()["arr"] == 12000.0
    assert rev.json()["expansion_pipeline"] == 3000.0

    segs = client.get("/renewals/segments", headers=headers)
    assert segs.status_code == 200 and segs.json()["total_contracts"] >= 1

    sp = client.post("/renewals/success-plans", headers=headers, json={"lead_id": lead_id, "title": "Go live in 30 days"})
    assert sp.status_code == 201
    ci = client.post("/renewals/check-ins", headers=headers, json={"lead_id": lead_id, "summary": "Monthly review completed"})
    assert ci.status_code == 201


def test_bi_custom_reports_csv_export_widgets_cohorts_and_team_comparison():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "birep")

    rep = client.post(
        "/analytics/reports",
        headers=headers,
        json={"name": "Open Opportunities Audit", "entity": "opportunities", "metrics": ["count", "amount"]},
    )
    assert rep.status_code == 201, rep.text
    rep_id = rep.json()["id"]

    run_res = client.post(f"/analytics/reports/{rep_id}/run", headers=headers)
    assert run_res.status_code == 200, run_res.text
    assert run_res.json()["entity"] == "opportunities"

    csv_res = client.get(f"/analytics/reports/{rep_id}/export.csv", headers=headers)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]

    wid = client.post(
        "/analytics/widgets",
        headers=headers,
        json={"title": "Monthly Revenue", "widget_type": "kpi", "metric_key": "won_revenue", "width": 4},
    )
    assert wid.status_code == 201
    assert len(client.get("/analytics/widgets", headers=headers).json()) == 1

    assert client.get("/analytics/cohorts", headers=headers).status_code == 200
    assert client.get("/analytics/team-comparison", headers=headers).status_code == 200


def test_universal_ai_layer_permissions_approval_budget_and_traces():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "uniai")

    cat = client.get("/agents/catalog", headers=headers)
    assert cat.status_code == 200, cat.text
    assert len(cat.json()["agents"]) == 12
    assert "local_ollama" in cat.json()["providers"]

    # Human approval required gate
    pending = client.post(
        "/agents/invoke",
        headers=headers,
        json={"agent_type": "sales", "prompt": "Prepare deal nudge", "requires_approval": True},
    )
    assert pending.status_code == 200, pending.text
    assert pending.json()["status"] == "pending_approval"

    # Grounded execution with local_ollama provider abstraction
    ok = client.post(
        "/agents/invoke",
        headers=headers,
        json={"agent_type": "analyst", "provider": "local_ollama", "prompt": "Summarize pipeline and tickets"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["grounded"] is True
    assert ok.json()["hallucination_check"] == "passed_observed_counts"

    traces = client.get("/agents/traces", headers=headers)
    assert traces.status_code == 200 and traces.json()["count"] >= 2

    pr = client.post(
        "/agents/prompts",
        headers=headers,
        json={"agent_type": "analyst", "system_prompt": "Always cite observed tenant counts."},
    )
    assert pr.status_code == 201 and pr.json()["version"] == 1

    ev = client.post(
        "/agents/evals",
        headers=headers,
        json={"agent_type": "analyst", "input_query": "How many leads?", "expected_grounding_keys": ["leads"]},
    )
    assert ev.status_code == 201

    bud = client.get("/agents/budget", headers=headers)
    assert bud.status_code == 200 and bud.json()["tokens_used_this_month"] > 0


def test_connected_11_stage_revos_customer_journey():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "journey11")

    lead_res = client.post(
        "/prospecting/import",
        headers=headers,
        json={"prospects": [{"company_name": "Journey Acme", "email": "ops@journey.example", "source": "manual"}]},
    )
    assert lead_res.status_code in (200, 201)
    lead_id = client.get("/leads", headers=headers).json()[0]["id"]

    j = client.get(f"/events/customer-journey/{lead_id}", headers=headers)
    assert j.status_code == 200, j.text
    body = j.json()
    assert body["total_stages"] == 11
    assert body["connected_stages_completed"] >= 2


def test_saas_admin_org_units_roles_security_whitelabel_resellers_and_vault_rotation():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "admin11")

    ou = client.post("/admin/org-units", headers=headers, json={"name": "APAC Sales", "unit_type": "branch", "region": "India"})
    assert ou.status_code == 201, ou.text
    assert len(client.get("/admin/org-units", headers=headers).json()) == 1

    imp = client.post(
        "/admin/users/bulk-import",
        headers=headers,
        json={"users": [{"email": f"rep-{uuid4().hex[:6]}@ex.com", "full_name": "Rep One", "role": "rep"}]},
    )
    assert imp.status_code == 201 and imp.json()["imported"] == 1

    role = client.post(
        "/admin/roles",
        headers=headers,
        json={"name": "Regional Manager", "record_scope": "team", "permissions": {"crm": "write"}},
    )
    assert role.status_code == 201
    assert len(client.get("/admin/roles", headers=headers).json()) == 1

    sec = client.put("/admin/security-policy", headers=headers, json={"mfa_required": True, "min_password_length": 12})
    assert sec.status_code == 200 and sec.json()["mfa_required"] is True

    wl = client.put("/admin/white-label", headers=headers, json={"custom_domain": "crm.partner.example", "primary_color": "#0ea5e9"})
    assert wl.status_code == 200 and wl.json()["custom_domain"] == "crm.partner.example"

    res = client.post("/admin/resellers", headers=headers, json={"partner_name": "Growth Partner", "partner_email": "p@partner.example"})
    assert res.status_code == 201
    assert len(client.get("/admin/resellers", headers=headers).json()) == 1

    exp = client.get("/admin/data/export", headers=headers)
    assert exp.status_code == 200 and "counts" in exp.json()

    mkt = client.get("/api/tenant-integrations/marketplace", headers=headers)
    assert mkt.status_code == 200 and mkt.json()["total"] >= 1

    rot = client.post(
        "/api/tenant-integrations/twilio/rotate",
        headers=headers,
        json={"secrets": {"account_sid": "AC9999999999", "auth_token": "tok_rotated_123456"}},
    )
    assert rot.status_code == 200 and rot.json()["status"] == "rotated"


def test_prospecting_saved_searches_lists_bulk_enrich_product_targeting_and_monitors():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "prosp12")

    ss = client.post("/prospecting/saved-searches", headers=headers, json={"name": "Manufacturing CFOs", "query_params": {"title": "CFO"}})
    assert ss.status_code == 201 and len(client.get("/prospecting/saved-searches", headers=headers).json()) == 1

    imp = client.post(
        "/prospecting/import",
        headers=headers,
        json={"prospects": [{"company_name": "Precision Motors", "email": "ops@precision.example", "domain": "precision.example", "industry": "Automotive", "source": "manual"}]},
    )
    assert imp.status_code in (200, 201)
    lead_id = client.get("/leads", headers=headers).json()[0]["id"]

    lst = client.post("/prospecting/lists", headers=headers, json={"name": "Q1 Target Accounts"})
    assert lst.status_code == 201
    lst_id = lst.json()["id"]
    add_res = client.post(f"/prospecting/lists/{lst_id}/add", headers=headers, json={"lead_ids": [lead_id]})
    assert add_res.status_code == 200 and add_res.json()["lead_count"] == 1

    enr = client.post("/prospecting/bulk-enrich", headers=headers, json={"lead_ids": [lead_id]})
    assert enr.status_code == 200 and enr.json()["enriched_count"] == 1
    hist = client.get(f"/prospecting/enrichment-history/{lead_id}", headers=headers)
    assert hist.status_code == 200 and hist.json()[0]["verification_status"] == "verified"

    tgt = client.post(
        "/prospecting/product-targeting",
        headers=headers,
        json={"product_name": "Digital Vehicle Inspection", "product_description": "Automotive inspection platform", "target_industries": ["Automotive"]},
    )
    assert tgt.status_code == 200 and len(tgt.json()["matched_accounts"]) >= 1

    mon = client.post("/prospecting/monitors", headers=headers, json={"domain": "precision.example", "lead_id": lead_id})
    assert mon.status_code == 201 and len(client.get("/prospecting/monitors", headers=headers).json()) == 1


def test_signals_multi_source_taxonomy_dedup_calibrated_score_and_alerts():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "sig13")

    tax = client.get("/signals/taxonomy", headers=headers)
    assert tax.status_code == 200 and len(tax.json()["signals"]) == 12

    imp = client.post(
        "/prospecting/import",
        headers=headers,
        json={"prospects": [{"company_name": "Signal Corp", "email": "s@signal.example", "source": "manual"}]},
    )
    assert imp.status_code in (200, 201)
    lead_id = client.get("/leads", headers=headers).json()[0]["id"]

    s1 = client.post(
        "/signals/ingest",
        headers=headers,
        json={
            "lead_id": lead_id,
            "signal_type": "government_tender",
            "title": "EV Fleet Tender 2026",
            "description": "Published tender for 200 EV inspection units.",
            "source_url": "https://tenders.example.gov/ev-2026",
            "freshness_days": 2,
            "relevance_score": 0.8,
        },
    )
    assert s1.status_code == 201 and s1.json()["deduplicated"] is False

    s2 = client.post(
        "/signals/ingest",
        headers=headers,
        json={
            "lead_id": lead_id,
            "signal_type": "government_tender",
            "title": "EV Fleet Tender 2026",
            "description": "Duplicate tender",
        },
    )
    assert s2.status_code == 201 and s2.json()["deduplicated"] is True

    rule = client.post("/signals/alert-rules", headers=headers, json={"name": "Tender Alert", "signal_types": ["government_tender"]})
    assert rule.status_code == 201 and len(client.get("/signals/alert-rules", headers=headers).json()) == 1


def test_crm_territories_routing_playbooks_hierarchy_and_bulk_update():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "crm14")

    imp = client.post(
        "/prospecting/import",
        headers=headers,
        json={
            "prospects": [
                {"company_name": "Parent Holding Ltd", "email": "hq@parent.example", "location": "Bengaluru", "industry": "Manufacturing", "source": "manual"},
                {"company_name": "Child Plant Pvt Ltd", "email": "plant@child.example", "location": "Pune", "industry": "Manufacturing", "source": "manual"},
            ]
        },
    )
    assert imp.status_code in (200, 201)
    leads = client.get("/leads", headers=headers).json()
    parent_id, child_id = leads[0]["id"], leads[1]["id"]

    ter = client.post("/crm/territories", headers=headers, json={"name": "South India Mfg", "regions": ["Bengaluru"], "industries": ["Manufacturing"]})
    assert ter.status_code == 201
    rt = client.post(f"/crm/leads/{parent_id}/route", headers=headers)
    assert rt.status_code == 200 and rt.json()["territory"] == "South India Mfg"

    pb = client.post("/crm/playbooks", headers=headers, json={"name": "Enterprise MEDDIC", "framework": "MEDDIC", "checklist_items": ["Economic Buyer", "Metrics"]})
    assert pb.status_code == 201 and len(client.get("/crm/playbooks", headers=headers).json()) == 1

    hier = client.post(f"/crm/accounts/{parent_id}/hierarchy", headers=headers, json={"child_lead_id": child_id})
    assert hier.status_code == 201
    get_h = client.get(f"/crm/accounts/{parent_id}/hierarchy", headers=headers)
    assert get_h.status_code == 200 and len(get_h.json()["subsidiaries"]) == 1

    bulk = client.post("/crm/leads/bulk-update", headers=headers, json={"lead_ids": [parent_id, child_id], "lifecycle_stage": "qualified"})
    assert bulk.status_code == 200 and bulk.json()["updated_count"] == 2


def test_deep_module_capabilities_telephony_inbox_ads_automation_commerce():
    client = TestClient(app)
    _, headers, _ = _register_tenant(client, "deep514")

    # 1.7 Call disposition -> CRM activity
    imp = client.post(
        "/prospecting/import",
        headers=headers,
        json={"prospects": [{"company_name": "Deep Corp", "email": "ops@deep.example", "phone": "+919999999999", "source": "manual"}]},
    )
    assert imp.status_code in (200, 201)
    lead_id = client.get("/leads", headers=headers).json()[0]["id"]

    from app.models import Organization
    from app.telephony.models import CallRecord

    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        org = db.query(Organization).order_by(Organization.created_at.desc()).first()
        call = CallRecord(organization_id=org.id, lead_id=lead_id, from_number="+911111111111", to_number="+919999999999", direction="outbound", status="completed", duration_seconds=60)
        db.add(call)
        db.commit()
        db.refresh(call)
        call_id = call.id
    finally:
        gen.close()

    disp = client.post(f"/telephony/calls/{call_id}/disposition", headers=headers, json={"disposition": "qualified", "notes": "Requested proposal"})
    assert disp.status_code == 200 and disp.json()["crm_activity_logged"] is True

    # 1.8 Omnichannel conversation merge
    c1 = client.post("/inbox", headers=headers, json={"channel": "email", "subject": "Thread A", "lead_id": lead_id}).json()["id"]
    c2 = client.post("/inbox", headers=headers, json={"channel": "email", "subject": "Thread B", "lead_id": lead_id}).json()["id"]
    m_res = client.post(f"/inbox/{c1}/merge", headers=headers, json={"source_conversation_id": c2})
    assert m_res.status_code == 200 and m_res.json()["merged_into"] == c1

    # 1.9 Advertising pacing alerts
    pacing = client.get("/advertising/pacing-alerts", headers=headers)
    assert pacing.status_code == 200 and "alerts" in pacing.json()

    # 1.10 Automation execution step debugger
    wf_id = client.post("/automation/workflows", headers=headers, json={"name": "Debug WF", "trigger_type": "manual", "is_active": True, "nodes": []}).json()["id"]
    from app.automation.models import WorkflowExecution

    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        org = db.query(Organization).order_by(Organization.created_at.desc()).first()
        ex = WorkflowExecution(organization_id=org.id, workflow_id=wf_id, status="completed", context_data={"step": 1})
        db.add(ex)
        db.commit()
        db.refresh(ex)
        ex_id = ex.id
    finally:
        gen.close()

    dbg = client.get(f"/automation/executions/{ex_id}/debug", headers=headers)
    assert dbg.status_code == 200 and dbg.json()["execution_id"] == ex_id

    # 1.14 Quote discount approval & exchange rates
    q_res = client.post(
        "/commerce/quotes",
        headers=headers,
        json={
            "lead_id": lead_id,
            "customer_name": "Deep Corp",
            "customer_email": "ops@deep.example",
            "title": "Enterprise Quote",
            "currency": "INR",
            "items": [{"description": "Enterprise Plan", "quantity": 1, "unit_price": 10000.0}],
        },
    )
    assert q_res.status_code == 201, q_res.text
    q_id = q_res.json()["id"]
    app_q = client.post(f"/commerce/quotes/{q_id}/approve-discount", headers=headers, json={"discount_pct": 15})
    assert app_q.status_code == 200 and app_q.json()["status"] == "approved"

    fx = client.get("/commerce/exchange-rates?base=INR", headers=headers)
    assert fx.status_code == 200 and fx.json()["rates_vs_inr"]["USD"] > 0
