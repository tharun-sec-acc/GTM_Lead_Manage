"""Tests for Google Sign-In (auth code flow, user/org provisioning)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth import google_login
from app.config import settings
from app.database import Base, get_db
from app.main import app


@pytest.fixture
def google_db(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'g.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    monkeypatch.setattr(settings, "google_client_id", "test-client-id")
    monkeypatch.setattr(settings, "google_client_secret", "test-secret")
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:3000")
    yield factory
    app.dependency_overrides.pop(get_db, None)


def _fake_exchange(code, redirect_uri):
    return {"id_token": "fake-id-token", "access_token": "ya29.fake"}


def _fake_identity(email="dev@example.com", name="Dev User",
                   verified=True):
    return {"email": email, "name": name, "email_verified": verified,
            "iss": "https://accounts.google.com", "aud": "test-client-id"}


def test_status_disabled_without_credentials(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "")
    client = TestClient(app)
    r = client.get("/auth/google/status")
    assert r.status_code == 200
    assert r.json()["enabled"] is False


def test_start_redirects_to_google(google_db):
    client = TestClient(app)
    r = client.get("/auth/google/start?redirect=/omnichannel",
                   follow_redirects=False)
    assert r.status_code == 302
    assert "accounts.google.com" in r.headers["location"]
    assert "client_id=test-client-id" in r.headers["location"]
    assert "scope=openid+email+profile" in r.headers["location"]
    assert "google_login_state" in r.headers.get("set-cookie", "")


def test_callback_creates_user_org_and_session(google_db, monkeypatch):
    monkeypatch.setattr(google_login, "_exchange_code", _fake_exchange)
    monkeypatch.setattr(google_login, "_verify_id_token",
                        lambda t: _fake_identity())
    client = TestClient(app)

    start = client.get("/auth/google/start?redirect=/omnichannel",
                       follow_redirects=False)
    state = start.cookies.get("google_login_state")
    assert state

    r = client.get(f"/auth/google/callback?code=abc&state={state}",
                   follow_redirects=False)
    assert r.status_code == 303
    location = r.headers["location"]
    assert location.startswith("http://localhost:3000/auth/callback?")
    assert "access_token=" not in location
    assert "refresh_token=" not in location
    assert "redirect=%2Fomnichannel" in location
    assert "access_token" in r.headers.get("set-cookie", "")

    with google_db() as s:
        user = s.scalar(select(User).where(User.email == "dev@example.com"))
        assert user is not None
        assert user.is_verified is True
        org = s.scalar(select(Organization))
        assert org is not None
        member = s.scalar(select(OrganizationMember).where(
            OrganizationMember.user_id == user.id))
        assert member is not None and member.role == "owner"


def test_callback_rejects_bad_state(google_db, monkeypatch):
    monkeypatch.setattr(google_login, "_exchange_code", _fake_exchange)
    monkeypatch.setattr(google_login, "_verify_id_token",
                        lambda t: _fake_identity())
    client = TestClient(app)
    client.get("/auth/google/start", follow_redirects=False)
    r = client.get("/auth/google/callback?code=abc&state=tampered",
                   follow_redirects=False)
    assert r.status_code == 400


def test_callback_unverified_email_redirects_error(google_db, monkeypatch):
    monkeypatch.setattr(google_login, "_exchange_code", _fake_exchange)
    monkeypatch.setattr(google_login, "_verify_id_token",
                        lambda t: _fake_identity(verified=False))
    client = TestClient(app)
    start = client.get("/auth/google/start", follow_redirects=False)
    state = start.cookies.get("google_login_state")
    r = client.get(f"/auth/google/callback?code=abc&state={state}",
                   follow_redirects=False)
    assert r.status_code == 303
    assert "google_error=email_unverified" in r.headers["location"]


def test_callback_existing_user_reuses_org(google_db, monkeypatch):
    monkeypatch.setattr(google_login, "_exchange_code", _fake_exchange)
    monkeypatch.setattr(google_login, "_verify_id_token",
                        lambda t: _fake_identity(email="existing@x.com"))
    with google_db() as s:
        org = Organization(id="org-exist", name="Existing", slug="exist",
                           plan="pro")
        user = User(id="user-exist", email="existing@x.com",
                    hashed_password="x", full_name="Existing",
                    is_active=True, is_verified=True)
        s.add_all([org, user])
        s.flush()
        s.add(OrganizationMember(organization_id=org.id,
                                 user_id=user.id, role="admin",
                                 status="active"))
        s.commit()

    client = TestClient(app)
    start = client.get("/auth/google/start", follow_redirects=False)
    state = start.cookies.get("google_login_state")
    r = client.get(f"/auth/google/callback?code=abc&state={state}",
                   follow_redirects=False)
    assert r.status_code == 303
    assert "access_token=" not in r.headers["location"]
    assert client.get("/auth/me").status_code == 200
    for name in ("access_token", "refresh_token"):
        assert any(cookie.startswith(name + "=") and "HttpOnly" in cookie
                   for cookie in r.headers.get_list("set-cookie"))
    with google_db() as s:
        # No second org created for the existing member.
        assert len(s.scalars(select(Organization)).all()) == 1
