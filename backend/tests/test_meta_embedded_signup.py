"""Meta Embedded Signup backend tests with mocked Graph API."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.models import OAuthConnection, Organization, OrganizationMember, User
from app.auth.security import create_access_token
from app.config import settings
from app.conversations.models import ConversationAccount
from app.database import Base, get_db
from app.main import app
from app.meta.client import MetaAPIError, MetaOAuthClient


@pytest.fixture
def meta_signup_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "meta_app_id", "123456789")
    monkeypatch.setattr(settings, "meta_app_secret", "app-secret-value")
    monkeypatch.setattr(settings, "meta_oauth_config_id", "cfg-999")
    monkeypatch.setattr(settings, "meta_oauth_redirect_uri", "https://app.example/meta/callback")
    engine = create_engine(f"sqlite:///{tmp_path / 'signup.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    with factory() as s:
        s.add_all([
            Organization(id="org-es-a", name="ES A", slug="es-a", plan="pro"),
            Organization(id="org-es-b", name="ES B", slug="es-b", plan="pro"),
            User(id="user-es-admin", email="es-admin@a.com", hashed_password="x", full_name="Admin"),
            User(id="user-es-viewer", email="es-viewer@a.com", hashed_password="x", full_name="Viewer"),
            OrganizationMember(organization_id="org-es-a", user_id="user-es-admin", role="admin", status="active"),
            OrganizationMember(organization_id="org-es-a", user_id="user-es-viewer", role="read_only", status="active"),
        ])
        s.commit()
    yield factory
    app.dependency_overrides.pop(get_db, None)


def _headers(user="user-es-admin", org="org-es-a", role="admin"):
    token, _, _ = create_access_token(user, org, role)
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org}


def _mock_graph(monkeypatch, *, phones=None, pages=None, exchange_error=None):
    calls = {}

    def exchange_code(self, code, redirect_uri=None):
        calls["exchange_code"] = {"code": code, "redirect_uri": redirect_uri}
        if exchange_error:
            raise exchange_error
        return {"access_token": "short-token", "scope": "whatsapp_business_management,business_management"}

    def exchange_long_lived(self, short_token):
        calls["long_lived"] = short_token
        return {"access_token": "long-token", "expires_in": 5184000}

    def list_pages(self, user_token):
        calls["list_pages_token"] = user_token
        return pages if pages is not None else [{
            "id": "PAGE_1", "name": "Alpha Page", "access_token": "page-token-1",
            "instagram_business_account": {"id": "IG_1", "username": "alpha"},
        }]

    def get_waba_phone_number(self, token, phone_number_id):
        calls["phone_token"] = token
        return {
            "id": phone_number_id, "display_phone_number": "+1 555 0100",
            "verified_name": "Alpha Business", "quality_rating": "GREEN",
        }

    def list_phone_numbers(self, token, waba_id):
        calls["list_numbers_waba"] = waba_id
        return phones if phones is not None else [{"id": "PHONE_2", "verified_name": "Alpha Two",
                                                   "display_phone_number": "+1 555 0102"}]

    monkeypatch.setattr(MetaOAuthClient, "exchange_code", exchange_code)
    monkeypatch.setattr(MetaOAuthClient, "exchange_long_lived", exchange_long_lived)
    monkeypatch.setattr(MetaOAuthClient, "list_pages", list_pages)
    monkeypatch.setattr(MetaOAuthClient, "get_waba_phone_number", get_waba_phone_number)
    monkeypatch.setattr(MetaOAuthClient, "list_phone_numbers", list_phone_numbers)
    return calls


def test_embedded_signup_config_and_permissions(meta_signup_db, monkeypatch):
    client = TestClient(app)
    res = client.get("/meta/embedded-signup/config", headers=_headers())
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["configured"] is True
    assert body["app_id"] == "123456789"
    assert body["config_id"] == "cfg-999"
    assert "secret" not in res.text.lower()

    assert client.get("/meta/embedded-signup/config").status_code == 401
    viewer = _headers("user-es-viewer", "org-es-a", "read_only")
    posted = client.post("/meta/embedded-signup", headers=viewer,
                         json={"code": "AQD-long-code-123", "phone_number_id": "PHONE_1"})
    assert posted.status_code == 403

    monkeypatch.setattr(settings, "meta_app_id", "")
    monkeypatch.setattr(settings, "meta_oauth_config_id", "")
    unconfigured = client.get("/meta/embedded-signup/config", headers=_headers())
    assert unconfigured.status_code == 200
    assert unconfigured.json()["configured"] is False


def test_embedded_signup_registers_whatsapp_and_channels(meta_signup_db, monkeypatch):
    calls = _mock_graph(monkeypatch)
    factory = meta_signup_db
    client = TestClient(app)
    res = client.post(
        "/meta/embedded-signup",
        headers=_headers(),
        json={"code": "AQD-code-abc-123456", "waba_id": "WABA_1", "phone_number_id": "PHONE_1"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "connected"
    assert body["connection"]["connected"] is True
    assert "PHONE_1" in {a["sender_id"] for a in body["whatsapp_accounts"]}
    # JS SDK code exchange does not send a redirect_uri.
    assert calls["exchange_code"]["redirect_uri"] == ""
    assert calls["long_lived"] == "short-token"

    with factory() as s:
        conn = s.scalar(select(OAuthConnection).where(
            OAuthConnection.organization_id == "org-es-a",
            OAuthConnection.provider == "meta",
        ))
        assert conn is not None and conn.status == "connected"
        assert b"long-token" not in (conn.access_token_encrypted or b"")  # stored encrypted
        assert conn.connection_metadata["flow"] == "embedded_signup"
        assert conn.connection_metadata["waba_id"] == "WABA_1"

        accounts = s.scalars(select(ConversationAccount).where(
            ConversationAccount.organization_id == "org-es-a")).all()
        by_channel = {a.channel: a for a in accounts}
        assert set(by_channel) == {"whatsapp", "messenger", "instagram"}
        assert by_channel["whatsapp"].sender_id == "PHONE_1"
        assert by_channel["messenger"].sender_id == "PAGE_1"
        assert by_channel["instagram"].sender_id == "IG_1"
        # Tenant isolation: nothing created for org B.
        assert s.scalar(select(ConversationAccount).where(
            ConversationAccount.organization_id == "org-es-b")) is None


def test_embedded_signup_discovers_phone_from_waba(meta_signup_db, monkeypatch):
    calls = _mock_graph(monkeypatch)
    client = TestClient(app)
    res = client.post(
        "/meta/embedded-signup",
        headers=_headers(),
        json={"code": "AQD-code-abc-123456", "waba_id": "WABA_9"},
    )
    assert res.status_code == 200, res.text
    assert calls["list_numbers_waba"] == "WABA_9"
    senders = {a["sender_id"] for a in res.json()["whatsapp_accounts"]}
    assert senders == {"PHONE_2"}


def test_embedded_signup_errors_leave_no_connection(meta_signup_db, monkeypatch):
    _mock_graph(monkeypatch, exchange_error=MetaAPIError("Invalid verification code", status_code=400))
    factory = meta_signup_db
    client = TestClient(app)
    res = client.post(
        "/meta/embedded-signup",
        headers=_headers(),
        json={"code": "AQD-code-abc-123456", "phone_number_id": "PHONE_1"},
    )
    assert res.status_code == 400
    with factory() as s:
        assert s.scalar(select(OAuthConnection).where(OAuthConnection.organization_id == "org-es-a")) is None

    # Missing waba/phone identifiers rejected before exchange.
    _mock_graph(monkeypatch)
    bad = client.post("/meta/embedded-signup", headers=_headers(), json={"code": "AQD-code-abc-123456"})
    assert bad.status_code == 400
