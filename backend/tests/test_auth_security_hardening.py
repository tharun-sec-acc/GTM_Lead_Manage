"""Security regressions for the authentication and session surface.

Covers the classes of bug that turn an authenticated SaaS into an open one:
anonymous tenant access, refresh tokens accepted as access tokens, reset links
leaked in responses, sessions that outlive a password change, and invitation
tokens redeemable by the wrong address.
"""

from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import (  # noqa: F401 (register models with Base.metadata)
    EmailVerificationToken,
    Organization,
    OrganizationInvitation,
    RevokedToken,
    User,
    now,
)
from app.auth.security import hash_token
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.rate_limit import reset as reset_limit

PASSWORD = "VerifiedPass123!"
NEW_PASSWORD = "RotatedPass456!"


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
def client(test_db, monkeypatch):
    monkeypatch.setattr(settings, "email_verification_enforced", True)
    monkeypatch.setattr(settings, "auth_allow_anonymous_fallback", False)
    monkeypatch.setattr(settings, "mail_send_enabled", False)
    monkeypatch.setattr(settings, "environment", "development")
    return TestClient(app)


def register(client, email):
    return client.post(
        "/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "full_name": "Security Tester",
            "organization_name": f"Org for {email}",
        },
    )


def verified_login(client, email, password=PASSWORD):
    token = register(client, email).json()["verification_token"]
    assert client.post("/auth/verify-email", json={"token": token}).status_code == 200
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---- Anonymous access -------------------------------------------------------

def test_anonymous_requests_cannot_read_tenant_data(client):
    for path in ("/leads", "/contacts", "/products", "/billing/subscription", "/auth/me"):
        res = client.get(path)
        assert res.status_code == 401, f"{path} leaked a {res.status_code} to an anonymous caller"


def test_anonymous_fallback_is_ignored_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "auth_allow_anonymous_fallback", True)
    monkeypatch.setattr(settings, "environment", "production")
    assert settings.anonymous_fallback_active is False
    assert client.get("/leads").status_code == 401


@pytest.mark.parametrize("prefix", ("/auth", "/api/auth"))
def test_auth_enforces_browser_origins_and_prevents_caching(client, prefix):
    body = {"email": "origin.check@example.com", "password": PASSWORD}
    rejected = client.post(f"{prefix}/login", json=body, headers={"Origin": "https://other.example"})
    assert rejected.status_code == 403
    assert rejected.headers["Cache-Control"] == "private, no-store"

    allowed = client.post(f"{prefix}/login", json=body, headers={"Origin": "http://localhost:3000"})
    assert allowed.status_code == 401
    assert allowed.headers["Cache-Control"] == "private, no-store"


def test_auth_validation_response_omits_submitted_credentials(client):
    response = client.post("/auth/login", json={"email": "invalid", "password": {"secret": "sample-password"}})
    assert response.status_code == 422
    assert "sample-password" not in response.text
    assert all("input" not in error for error in response.json()["detail"])


# ---- Token type confusion ---------------------------------------------------

def test_refresh_token_is_rejected_as_a_bearer_token(client):
    verified_login(client, "refresh.confusion@example.com")
    refresh = client.cookies.get("refresh_token")
    assert refresh
    client.cookies.clear()

    res = client.get("/auth/me", headers=bearer(refresh))
    assert res.status_code == 401


def test_unverified_registration_token_cannot_open_a_session(client):
    body = register(client, "unverified.session@example.com").json()
    client.cookies.clear()

    assert client.get("/auth/me", headers=bearer(body["access_token"])).status_code == 401


# ---- Password reset ---------------------------------------------------------

def test_forgot_password_never_returns_the_reset_token_in_production(client, monkeypatch):
    verified_login(client, "prod.reset@example.com")
    monkeypatch.setattr(settings, "environment", "production")

    res = client.post("/auth/forgot-password", json={"email": "prod.reset@example.com"})
    assert res.status_code == 200
    assert "reset_token" not in res.json()


def test_password_reset_kills_existing_sessions(client):
    email = "reset.sessions@example.com"
    session = verified_login(client, email)
    old_access = session["access_token"]
    client.cookies.clear()

    reset_token = client.post("/auth/forgot-password", json={"email": email}).json()["reset_token"]
    assert client.post(
        "/auth/reset-password", json={"token": reset_token, "new_password": NEW_PASSWORD}
    ).status_code == 200

    assert client.get("/auth/me", headers=bearer(old_access)).status_code == 401
    assert client.post("/auth/login", json={"email": email, "password": NEW_PASSWORD}).status_code == 200


def test_password_reset_consumes_sibling_links(client):
    email = "reset.siblings@example.com"
    verified_login(client, email)
    first = client.post("/auth/forgot-password", json={"email": email}).json()["reset_token"]
    second = client.post("/auth/forgot-password", json={"email": email}).json()["reset_token"]

    assert first != second
    assert client.post(
        "/auth/reset-password", json={"token": first, "new_password": NEW_PASSWORD}
    ).status_code == 400
    assert client.post(
        "/auth/reset-password", json={"token": second, "new_password": NEW_PASSWORD}
    ).status_code == 200


# ---- Password change --------------------------------------------------------

def test_password_change_retires_other_sessions_but_keeps_the_caller(client):
    email = "change.sessions@example.com"
    session = verified_login(client, email)
    old_access = session["access_token"]

    changed = client.post(
        "/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=bearer(old_access),
    )
    assert changed.status_code == 200, changed.text

    new_access = client.cookies.get("access_token")
    client.cookies.clear()

    assert client.get("/auth/me", headers=bearer(old_access)).status_code == 401
    assert new_access and client.get("/auth/me", headers=bearer(new_access)).status_code == 200
    assert client.post("/auth/login", json={"email": email, "password": NEW_PASSWORD}).status_code == 200


# ---- Refresh rotation and revocation ---------------------------------------

def test_refresh_tokens_are_single_use(client):
    verified_login(client, "refresh.rotate@example.com")
    refresh = client.cookies.get("refresh_token")

    first = client.post("/auth/refresh", json={"refresh_token": refresh})
    assert first.status_code == 200, first.text

    replay = client.post("/auth/refresh", json={"refresh_token": refresh})
    assert replay.status_code == 401


def test_logout_revokes_the_refresh_token(client):
    verified_login(client, "logout.refresh@example.com")
    refresh = client.cookies.get("refresh_token")
    access = client.cookies.get("access_token")

    assert client.post("/auth/logout", headers=bearer(access)).status_code == 200
    assert client.post("/auth/refresh", json={"refresh_token": refresh}).status_code == 401


# ---- Invitations ------------------------------------------------------------

def test_invitation_can_only_be_redeemed_by_the_invited_address(client, test_db):
    raw_invite = "invite-token-for-security-test-0001"
    with test_db() as session:
        org = Organization(name="Invite Target", slug="invite-target")
        session.add(org)
        session.flush()
        invitation = OrganizationInvitation(
            organization_id=org.id,
            email="invited@example.com",
            role="manager",
            token_hash=hash_token(raw_invite),
            expires_at=now() + timedelta(days=2),
            status="pending",
        )
        session.add(invitation)
        session.commit()
        org_id = org.id
        invitation_id = invitation.id

    hijack = client.post(
        "/auth/register",
        json={
            "email": "attacker@example.com",
            "password": PASSWORD,
            "full_name": "Attacker",
            "invitation_token": raw_invite,
        },
    )
    assert hijack.status_code == 201
    assert hijack.json()["organization"]["id"] != org_id
    with test_db() as session:
        assert session.get(OrganizationInvitation, invitation_id).status == "pending"

    joined = client.post(
        "/auth/register",
        json={
            "email": "invited@example.com",
            "password": PASSWORD,
            "full_name": "Invited User",
            "invitation_token": raw_invite,
        },
    )
    assert joined.status_code == 201
    assert joined.json()["organization"]["id"] == org_id
    assert joined.json()["user"]["role"] == "manager"


# ---- Enumeration ------------------------------------------------------------

def test_unknown_email_and_wrong_password_are_indistinguishable(client):
    verified_login(client, "enum@example.com")

    unknown = client.post(
        "/auth/login", json={"email": "missing@example.com", "password": PASSWORD}
    )
    wrong = client.post("/auth/login", json={"email": "enum@example.com", "password": "WrongPass123!"})

    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["detail"] == wrong.json()["detail"] == "Invalid email or password."


def test_resend_verification_is_rate_limited(client, monkeypatch):
    # Unique per run: the limiter keeps its counters in Redis, which outlives
    # a single test process.
    email = f"resend.limit.{uuid4().hex[:10]}@example.com"
    register(client, email)
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    # Counters live in Redis, so clear the caller-address bucket that earlier
    # runs of this suite filled. The email bucket starts clean (unique address).
    reset_limit("resend-verification:ip", "testclient")

    statuses = [
        client.post("/auth/resend-verification", json={"email": email}).status_code
        for _ in range(4)
    ]
    assert statuses[:3] == [200, 200, 200]
    assert statuses[3] == 429


def test_logout_all_invalidates_both_tokens(client):
    verified_login(client, "all.devices@example.com")
    access = client.cookies["access_token"]
    refresh = client.cookies["refresh_token"]
    assert client.post("/auth/logout-all").status_code == 200
    assert client.get("/auth/me", headers=bearer(access)).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": refresh}).status_code == 401


def test_refresh_requires_current_membership(client, test_db):
    from app.auth.models import OrganizationMember

    verified_login(client, "past.member@example.com")
    with test_db.begin() as session:
        session.query(OrganizationMember).update({"status": "inactive"})
    assert client.post("/auth/refresh").status_code == 401
