"""End-to-end coverage of registration, email verification, login and logout."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import EmailVerificationToken, RevokedToken, User  # noqa: F401 (register models)
from app.config import settings
from app.database import Base, get_db
from app.main import app

PASSWORD = "VerifiedPass123!"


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
    return TestClient(app)


def register(client, email="new.user@example.com", org="Pilot Labs"):
    return client.post(
        "/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "full_name": "New User",
            "organization_name": org,
        },
    )


def test_register_issues_verification_token(client):
    res = register(client)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["verification_token"]
    assert body["verification_email_sent"] is False  # mail disabled in tests


def test_login_blocked_until_email_verified(client):
    register(client)

    blocked = client.post("/auth/login", json={"email": "new.user@example.com", "password": PASSWORD})
    assert blocked.status_code == 403
    assert "not verified" in blocked.json()["detail"].lower()


def test_verify_email_then_login(client):
    token = register(client).json()["verification_token"]

    verified = client.post("/auth/verify-email", json={"token": token})
    assert verified.status_code == 200, verified.text
    assert verified.json()["email"] == "new.user@example.com"

    login = client.post("/auth/login", json={"email": "new.user@example.com", "password": PASSWORD})
    assert login.status_code == 200, login.text

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert me.status_code == 200
    assert me.json()["is_verified"] is True


def test_verification_token_is_single_use(client):
    token = register(client).json()["verification_token"]
    assert client.post("/auth/verify-email", json={"token": token}).status_code == 200

    replay = client.post("/auth/verify-email", json={"token": token})
    assert replay.status_code == 400
    assert "invalid or has expired" in replay.json()["detail"].lower()


def test_unknown_verification_token_rejected(client):
    res = client.post("/auth/verify-email", json={"token": "not-a-real-token-value"})
    assert res.status_code == 400


def test_resend_replaces_previous_token(client):
    first = register(client).json()["verification_token"]

    resent = client.post("/auth/resend-verification", json={"email": "new.user@example.com"})
    assert resent.status_code == 200
    second = resent.json()["verification_token"]
    assert second and second != first

    # The older link is invalidated by the newer request.
    assert client.post("/auth/verify-email", json={"token": first}).status_code == 400
    assert client.post("/auth/verify-email", json={"token": second}).status_code == 200


def test_resend_does_not_reveal_unknown_addresses(client):
    res = client.post("/auth/resend-verification", json={"email": "missing@example.com"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert "verification_token" not in body


def test_logout_revokes_access_token(client, test_db):
    token = register(client).json()["verification_token"]
    client.post("/auth/verify-email", json={"token": token})
    login = client.post("/auth/login", json={"email": "new.user@example.com", "password": PASSWORD})
    access_token = login.json()["access_token"]

    headers = {"Authorization": f"Bearer {access_token}"}
    assert client.get("/auth/me", headers=headers).status_code == 200

    logout = client.post("/auth/logout", headers=headers)
    assert logout.status_code == 200

    assert client.get("/auth/me", headers=headers).status_code == 401
    with test_db() as session:
        assert session.query(RevokedToken).count() >= 1


def test_anonymous_session_is_rejected(client):
    res = client.get("/auth/me")
    assert res.status_code == 401
    assert res.json()["detail"] == "Authentication required. Please log in."


def test_duplicate_registration_conflicts(client):
    register(client)
    assert register(client).status_code == 409


def test_verification_tokens_are_hashed(client, test_db):
    raw = register(client).json()["verification_token"]
    with test_db() as session:
        stored = session.query(EmailVerificationToken).all()
    assert len(stored) == 1
    assert stored[0].token_hash != raw


def test_login_accepts_stored_account_with_reserved_domain(client, test_db):
    """Seeded/demo accounts sign in even if registration would reject the address."""
    from app.auth.models import Organization, OrganizationMember
    from app.auth.security import hash_password

    with test_db() as db:
        org = Organization(name="Demo Org", slug="demo-org")
        user = User(
            email="pilot@workspace.local",
            hashed_password=hash_password(PASSWORD),
            full_name="Pilot Admin",
            is_active=True,
            is_verified=True,
        )
        db.add_all([org, user])
        db.flush()
        db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role="owner"))
        db.commit()

    login = client.post("/auth/login", json={"email": "pilot@workspace.local", "password": PASSWORD})
    assert login.status_code == 200, login.text
    assert login.json()["user"]["email"] == "pilot@workspace.local"

    wrong = client.post("/auth/login", json={"email": "pilot@workspace.local", "password": "WrongPass123!"})
    assert wrong.status_code == 401, wrong.text
