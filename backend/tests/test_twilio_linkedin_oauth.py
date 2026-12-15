"""Twilio OAuth REST consumer and LinkedIn organization-scope integration tests."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.models import OAuthConnection, Organization, OrganizationMember, User
from app.auth.security import create_access_token, encrypt_token
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.linkedin.client import LinkedInClient
from app.linkedin.service import LinkedInService
from app.telephony.providers.twilio import TwilioVoiceAdapter
from app.twilio.client import TwilioOAuthClient
from app.twilio.service import TwilioService


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None, text: str = ""):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = text or str(self._payload)

    def json(self):
        return self._payload


@pytest.fixture
def oauth_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "twilio_oauth_client_id", "twilio-client")
    monkeypatch.setattr(settings, "twilio_oauth_client_secret", "twilio-secret")
    engine = create_engine(
        f"sqlite:///{tmp_path / 'oauth.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    with factory() as session:
        session.add(Organization(id="org-oauth", name="OAuth Org", slug="oauth-org", plan="pro"))
        session.flush()
        session.add(User(id="user-oauth", email="oauth@org.test", hashed_password="x", full_name="Owner"))
        session.add(OrganizationMember(
            organization_id="org-oauth", user_id="user-oauth", role="admin", status="active",
        ))
        session.commit()
    yield factory
    app.dependency_overrides.pop(get_db, None)


def _headers() -> dict[str, str]:
    token, _, _ = create_access_token("user-oauth", "org-oauth", "admin")
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": "org-oauth"}


def test_twilio_oauth_callback_registers_connection_and_adapter_uses_bearer(oauth_db, monkeypatch):
    token_calls = {}

    def fake_post(url, data=None, headers=None, timeout=None):
        token_calls["url"] = url
        token_calls["data"] = data
        return _FakeResponse(200, {
            "access_token": "twilio-access-1",
            "refresh_token": "twilio-refresh-1",
            "expires_in": 3600,
            "token_type": "Bearer",
        })

    monkeypatch.setattr("app.twilio.client.httpx.post", fake_post)
    monkeypatch.setattr(
        "app.twilio.service.httpx.get",
        lambda *a, **k: _FakeResponse(200, {
            "accounts": [{"sid": "AC_OAUTH_1", "friendly_name": "Main Account", "status": "active"}],
        }),
    )

    with oauth_db() as session:
        service = TwilioService(session, "org-oauth", "user-oauth")
        url, state = service.generate_authorization_url("browser-hash")
        assert url.startswith("https://oauth.twilio.com/v2/authorize?")
        assert "client_id=twilio-client" in url
        conn = service.handle_oauth_callback("auth-code", state)
        session.commit()
        assert conn.provider == "twilio"
        assert conn.status == "connected"
        assert conn.account_id == "AC_OAUTH_1"
        assert conn.connection_metadata["account_sid"] == "AC_OAUTH_1"
        assert conn.access_token_encrypted and b"twilio-access-1" not in conn.access_token_encrypted
        assert token_calls["data"]["grant_type"] == "authorization_code"
        assert token_calls["data"]["code"] == "auth-code"

    # The telephony adapter must use the OAuth bearer token for Twilio REST calls
    # without classic account_sid/auth_token credentials.
    bearer_headers = []

    def fake_get(url, headers=None, timeout=None):
        bearer_headers.append(("GET", url, headers.get("Authorization")))
        return _FakeResponse(200, {"accounts": [{"sid": "AC_OAUTH_1", "friendly_name": "Main Account"}]})

    def fake_request(method, url, headers=None, timeout=None, **kwargs):
        bearer_headers.append((method, url, headers.get("Authorization")))
        return _FakeResponse(200, {
            "sid": "AC_OAUTH_1", "friendly_name": "Main Account", "status": "active",
        })

    monkeypatch.setattr("app.telephony.providers.twilio.httpx.get", fake_get)
    monkeypatch.setattr("app.telephony.providers.twilio.httpx.request", fake_request)

    with oauth_db() as session:
        adapter = TwilioVoiceAdapter(session, "org-oauth", credentials={})
        result = adapter.verify_credentials()
        assert result["ok"] is True
        assert result["account_sid"] == "AC_OAUTH_1"
        assert any(h[2] == "Bearer twilio-access-1" for h in bearer_headers)

    # Connection status and verify routes expose the stored OAuth connection.
    monkeypatch.setattr(
        "app.twilio.client.httpx.request",
        lambda method, url, **kw: _FakeResponse(200, {"accounts": [
            {"sid": "AC_OAUTH_1", "friendly_name": "Main Account", "status": "active"},
        ]}),
    )
    client = TestClient(app)
    status_res = client.get("/twilio/connection", headers=_headers())
    assert status_res.status_code == 200, status_res.text
    assert status_res.json()["connected"] is True
    assert status_res.json()["account_sid"] == "AC_OAUTH_1"

    verify_res = client.post("/twilio/verify", headers=_headers())
    assert verify_res.status_code == 200, verify_res.text
    assert verify_res.json()["verified"] is True
    assert verify_res.json()["accounts"][0]["sid"] == "AC_OAUTH_1"

    # Expired access tokens refresh with the stored refresh token.
    with oauth_db() as session:
        conn = session.scalar(select(OAuthConnection).where(OAuthConnection.provider == "twilio"))
        conn.access_token_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        session.commit()
        refresh_calls = []

        def fake_refresh_post(url, data=None, headers=None, timeout=None):
            refresh_calls.append(data)
            return _FakeResponse(200, {
                "access_token": "twilio-access-2",
                "refresh_token": "twilio-refresh-2",
                "expires_in": 3600,
            })

        monkeypatch.setattr("app.twilio.client.httpx.post", fake_refresh_post)
        token = TwilioOAuthClient(session, "org-oauth").get_access_token()
        assert token == "twilio-access-2"
        assert refresh_calls[0]["grant_type"] == "refresh_token"
        assert refresh_calls[0]["refresh_token"] == "twilio-refresh-1"


def test_linkedin_org_pages_and_organization_posts(oauth_db, monkeypatch):
    calls = []

    def fake_request(method, url, headers=None, json=None, params=None, timeout=None):
        calls.append({
            "method": method, "url": url, "json": json,
            "params": params, "auth": (headers or {}).get("Authorization"),
        })
        if url.endswith("/organizationalEntityAcls"):
            return _FakeResponse(200, {"elements": [
                {"roleAssignee": "urn:li:organization:98765"},
            ]})
        if url.endswith("/rest/posts"):
            return _FakeResponse(201, {"id": "urn:li:share:123"})
        return _FakeResponse(200, {})

    monkeypatch.setattr("app.linkedin.client.httpx.request", fake_request)

    with oauth_db() as session:
        session.add(OAuthConnection(
            organization_id="org-oauth", user_id="user-oauth", provider="linkedin",
            account_email="oauth@org.test", account_id="member-1",
            status="connected", scopes=["openid", "profile", "email", "w_member_social",
                                        "w_organization_social", "r_organization_social",
                                        "rw_organization_admin"],
            access_token_encrypted=encrypt_token("li-access-1"),
            refresh_token_encrypted=encrypt_token("li-refresh-0"),
            access_token_expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            connection_metadata={"member_id": "member-1", "name": "OAuth Owner"},
        ))
        session.commit()

    client = TestClient(app)
    pages = client.get("/linkedin/organization-pages", headers=_headers())
    assert pages.status_code == 200, pages.text
    assert pages.json()["pages"] == [
        {"organization_id": "98765", "author_urn": "urn:li:organization:98765"},
    ]
    acl_call = calls[-1]
    assert acl_call["auth"] == "Bearer li-access-1"
    assert acl_call["params"]["q"] == "roleAssignee"
    assert acl_call["params"]["role"] == "ADMINISTRATOR"

    posted = client.post(
        "/linkedin/posts/organization",
        headers=_headers(),
        json={"organization_id": "98765", "text": "Organization update", "visibility": "PUBLIC"},
    )
    assert posted.status_code == 200, posted.text
    post_call = calls[-1]
    assert post_call["method"] == "POST"
    assert post_call["url"].endswith("/rest/posts")
    assert post_call["json"]["author"] == "urn:li:organization:98765"
    assert post_call["json"]["commentary"] == "Organization update"
    assert post_call["auth"] == "Bearer li-access-1"


def test_linkedin_token_refresh_is_persisted(oauth_db, monkeypatch):
    with oauth_db() as session:
        conn = session.add(OAuthConnection(
            organization_id="org-oauth", user_id="user-oauth", provider="linkedin",
            account_email="oauth@org.test", account_id="member-1",
            status="connected", scopes=["openid", "w_member_social"],
            access_token_encrypted=encrypt_token("expired-token"),
            refresh_token_encrypted=encrypt_token("li-refresh-1"),
            access_token_expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
            connection_metadata={"member_id": "member-1"},
        ))
        session.commit()

    monkeypatch.setattr(settings, "linkedin_client_id", "li-client")
    monkeypatch.setattr(settings, "linkedin_client_secret", "li-secret")

    def fake_post(url, data=None, timeout=None):
        assert data["grant_type"] == "refresh_token"
        assert data["refresh_token"] == "li-refresh-1"
        return _FakeResponse(200, {
            "access_token": "li-access-new",
            "expires_in": 3600,
            "scope": "openid w_member_social",
        })

    monkeypatch.setattr("app.linkedin.client.httpx.post", fake_post)
    with oauth_db() as session:
        token = LinkedInClient(session, "org-oauth").get_access_token()
        session.commit()
        assert token == "li-access-new"
        stored = session.scalar(select(OAuthConnection).where(OAuthConnection.provider == "linkedin"))
        assert stored.status == "connected"
        assert stored.scopes == ["openid", "w_member_social"]
