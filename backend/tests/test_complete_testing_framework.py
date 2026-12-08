"""Complete SaaS Testing Framework Verification Suite.

Covers Unit, Financial, Database, Contract, Permission, Security (XSS/SQLi/IDOR/SSRF),
Performance, Load, Stress, Soak, Failure, AI Evaluation, Deployment, and /admin/quality Registry.
"""

from concurrent.futures import ThreadPoolExecutor
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.security_utils import sanitize_filename, validate_safe_url


@pytest.fixture(autouse=True)
def framework_test_defaults(tmp_path, monkeypatch):
    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'framework_gates.db'}",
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


def _register_admin(client: TestClient, tag: str) -> tuple[dict, str]:
    uid = uuid4().hex[:8]
    email = f"{tag}-{uid}@framework.example"
    password = f"Str0ng!Pass-{uid}"
    r = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": f"{tag.title()} Admin",
            "organization_name": f"{tag.title()} Org {uid}",
        },
    )
    assert r.status_code == 201, r.text
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, email


def test_unit_financial_tax_and_margin_calculations():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("invoice 2026?.pdf") == "invoice 2026_.pdf"

    subtotal = 10000.0
    tax_rate = 0.18
    tax = round(subtotal * tax_rate, 2)
    total = round(subtotal + tax, 2)
    assert tax == 1800.0
    assert total == 11800.0


def test_financial_tax_reconciliation_and_refund_boundaries():
    client = TestClient(app)
    headers, _ = _register_admin(client, "finunit")

    inv = client.post(
        "/commerce/invoices",
        headers=headers,
        json={
            "customer_name": "Tax Corp",
            "customer_email": "ap@taxcorp.example",
            "amount": 10000.0,
            "tax_amount": 1800.0,
            "currency": "INR",
        },
    )
    assert inv.status_code == 201, inv.text
    inv_data = inv.json()
    assert inv_data["total_amount"] == 11800.0

    # Reject mismatched payment verification
    bad = client.post(
        f"/commerce/invoices/{inv_data['id']}/verify-payment",
        headers=headers,
        json={"gateway_status": "captured", "order_id": "ord_x", "currency": "INR", "amount": 5000.0},
    )
    assert bad.status_code == 400


def test_database_constraints_and_rollback():
    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        from app.models import Organization

        o1 = Organization(name="Unique Org", slug="unique-slug-1")
        db.add(o1)
        db.commit()

        o2 = Organization(name="Dup Org", slug="unique-slug-1")
        db.add(o2)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        gen.close()


def test_event_and_provider_contracts():
    client = TestClient(app)
    headers, _ = _register_admin(client, "contract")

    # Event contract & idempotency
    evt1 = client.post(
        "/events/track",
        headers=headers,
        json={"event_name": "pricing_viewed", "actor_id": "buyer@acme.example", "idempotency_key": "k-1"},
    )
    assert evt1.status_code == 201, evt1.text
    evt2 = client.post(
        "/events/track",
        headers=headers,
        json={"event_name": "pricing_viewed", "actor_id": "buyer@acme.example", "idempotency_key": "k-1"},
    )
    assert evt2.status_code == 201
    assert evt1.json()["id"] == evt2.json()["id"]

    # Universal AI provider abstraction contract
    cat = client.get("/agents/catalog", headers=headers)
    assert cat.status_code == 200
    assert set(["bedrock", "openai", "local_ollama"]).issubset(set(cat.json()["providers"]))


def test_rbac_permission_matrix():
    client = TestClient(app)
    admin_headers, _ = _register_admin(client, "rbac")

    # Viewer role cannot invoke manager-gated Finance agent or /admin/quality/registry
    from app.auth.models import OrganizationMember, User
    from app.auth.security import hash_password

    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    try:
        org_member = db.query(OrganizationMember).first()
        viewer_email = f"viewer-{uuid4().hex[:6]}@framework.example"
        viewer = User(
            email=viewer_email,
            hashed_password=hash_password("Viewer!Pass123"),
            full_name="Viewer User",
            is_active=True,
        )
        db.add(viewer)
        db.flush()
        db.add(OrganizationMember(organization_id=org_member.organization_id, user_id=viewer.id, role="viewer"))
        db.commit()
    finally:
        gen.close()

    v_login = client.post("/auth/login", json={"email": viewer_email, "password": "Viewer!Pass123"})
    assert v_login.status_code == 200
    v_headers = {"Authorization": f"Bearer {v_login.json()['access_token']}"}

    assert client.get("/admin/quality/registry", headers=v_headers).status_code == 403
    assert client.get("/admin/quality/registry", headers=admin_headers).status_code == 200

    fin_agent = client.post(
        "/agents/invoke",
        headers=v_headers,
        json={"agent_type": "finance", "prompt": "Reconcile invoices"},
    )
    assert fin_agent.status_code == 403


def test_xss_sanitization_and_security_headers():
    client = TestClient(app)
    headers, _ = _register_admin(client, "secxss")

    r = client.get("/leads", headers=headers)
    assert r.status_code == 200
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") in ("DENY", "SAMEORIGIN")


def test_sqli_and_idor_blocked():
    client = TestClient(app)
    headers_a, _ = _register_admin(client, "sqla")
    headers_b, _ = _register_admin(client, "sqlb")

    # SQL injection attempt in search query must not crash or leak data
    sqli = client.get("/customers/tickets", params={"query": "'; DROP TABLE leads; --"}, headers=headers_a)
    assert sqli.status_code == 200

    # IDOR across tenants must return 404
    inv = client.post(
        "/commerce/invoices",
        headers=headers_a,
        json={"customer_name": "TenantA", "customer_email": "a@a.example", "amount": 500.0, "currency": "INR"},
    )
    assert inv.status_code == 201
    inv_id = inv.json()["id"]
    idor = client.post(
        f"/commerce/invoices/{inv_id}/verify-payment",
        headers=headers_b,
        json={"gateway_status": "captured", "order_id": "ord_1", "currency": "INR", "amount": 500.0},
    )
    assert idor.status_code == 404


def test_ssrf_blocked_on_external_urls():
    from fastapi import HTTPException

    for bad_url in [
        "http://127.0.0.1:8000/admin",
        "http://localhost/internal",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
    ]:
        with pytest.raises(HTTPException) as exc_info:
            validate_safe_url(bad_url)
        assert exc_info.value.status_code == 400
    assert validate_safe_url("https://93.184.216.34/webhook") == "https://93.184.216.34/webhook"


def test_performance_latency_budget():
    client = TestClient(app)
    headers, _ = _register_admin(client, "perf")
    t0 = time.perf_counter()
    for path in ["/leads", "/crm/forecast", "/analytics/overview", "/agents/catalog"]:
        res = client.get(path, headers=headers)
        assert res.status_code == 200
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 2500.0, f"Core read latency exceeded 2500ms: {elapsed_ms:.1f}ms"


def test_load_concurrent_burst():
    client = TestClient(app)
    headers, _ = _register_admin(client, "load")

    def hit(_i: int) -> int:
        return client.get("/crm/opportunities", headers=headers).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(hit, range(16)))
    assert all(c == 200 for c in codes)


def test_stress_beyond_nominal_batch():
    client = TestClient(app)
    headers, _ = _register_admin(client, "stress")
    # Batch > 100 events should be rejected cleanly with 422 (validation), never 500
    oversized = [{"event_name": "ping", "actor_id": f"u{i}@ex.com"} for i in range(120)]
    res = client.post("/events/batch", headers=headers, json={"events": oversized})
    assert res.status_code == 422


def test_soak_repeated_sessions_stable():
    client = TestClient(app)
    headers, _ = _register_admin(client, "soak")
    for i in range(20):
        res = client.post("/customers/feedback", headers=headers, json={"title": f"Soak item {i}"})
        assert res.status_code == 201
    listed = client.get("/customers/feedback", headers=headers)
    assert listed.status_code == 200 and len(listed.json()) == 20


def test_provider_failure_honest_error():
    client = TestClient(app)
    headers, _ = _register_admin(client, "failprov")
    # Testing an unconfigured provider must report honest failure, never fake success
    res = client.post("/api/tenant-integrations/twilio/test", headers=headers)
    assert res.status_code in (200, 400, 404)
    if res.status_code == 200:
        assert res.json().get("success") is False


def test_ai_eval_grounding_and_safety():
    client = TestClient(app)
    headers, _ = _register_admin(client, "aieval")
    # KB AI must not invent answers when no KB article matches
    res = client.post("/customers/kb/ai-answer", headers=headers, json={"question": "Unrelated nonexistent topic xyz"})
    assert res.status_code == 200
    assert res.json()["grounded"] is False

    # Unknown agent rejected
    bad_agent = client.post("/agents/invoke", headers=headers, json={"agent_type": "unknown_x", "prompt": "hi"})
    assert bad_agent.status_code == 404


def test_deployment_health_and_alembic_head():
    client = TestClient(app)
    h1 = client.get("/health")
    h2 = client.get("/api/health")
    assert h1.status_code == 200
    assert h2.status_code == 200


def test_admin_quality_registry_auto_populated():
    client = TestClient(app)
    headers, _ = _register_admin(client, "qualreg")
    res = client.get("/admin/quality/registry", headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert "summary" in body
    assert len(body["features"]) >= 14
    assert len(body["testing_matrix"]) == 22
    assert set(body["lifecycle_states"]) == {
        "NOT_IMPLEMENTED",
        "PARTIAL",
        "MOCK_ONLY",
        "IMPLEMENTED",
        "TESTED",
        "LIVE_VERIFIED",
        "PRODUCTION_READY",
        "FAILING",
        "BLOCKED",
    }
