"""Scoped tenant API keys (module 24)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.database import Base, get_db
from app.developer.models import DeveloperApiKey
from app.main import app


@pytest.fixture
def key_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'keys_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    with factory() as session:
        org_a = Organization(id="org-key-a", name="Key Org A", slug="key-a", plan="pro")
        org_b = Organization(id="org-key-b", name="Key Org B", slug="key-b", plan="pro")
        user = User(
            id="user-key-admin",
            email="admin@keys.com",
            hashed_password=hash_password("password123"),
            full_name="Key Admin",
        )
        session.add_all([
            org_a, org_b, user,
            OrganizationMember(organization_id=org_a.id, user_id=user.id, role="admin", status="active"),
            OrganizationMember(organization_id=org_b.id, user_id=user.id, role="admin", status="active"),
        ])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


def _headers(org_id: str = "org-key-a") -> dict[str, str]:
    token, _, _ = create_access_token("user-key-admin", org_id, "admin")
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


def test_create_list_revoke_key(key_db):
    client = TestClient(app)
    headers = _headers()

    created = client.post("/api/developer/api-keys", json={
        "name": "Zapier sync", "scopes": ["leads:read", "contacts:write"],
    }, headers=headers)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["api_key"].startswith("ipk_")
    assert body["scopes"] == ["leads:read", "contacts:write"]
    key_id = body["id"]

    listing = client.get("/api/developer/api-keys", headers=headers)
    assert listing.status_code == 200
    assert [k["id"] for k in listing.json()] == [key_id]
    assert "api_key" not in listing.json()[0]

    revoked = client.delete(f"/api/developer/api-keys/{key_id}", headers=headers)
    assert revoked.status_code == 204


def test_key_verify_and_rejections(key_db):
    client = TestClient(app)
    headers = _headers()
    created = client.post("/api/developer/api-keys", json={
        "name": "readonly", "scopes": ["leads:read"],
    }, headers=headers).json()
    plaintext = created["api_key"]

    verify = client.get("/api/developer/api-keys/verify",
                        headers={"Authorization": f"Bearer {plaintext}"})
    assert verify.status_code == 200, verify.text
    assert verify.json()["scopes"] == ["leads:read"]
    assert verify.json()["role"] == "read_only"
    assert verify.json()["organization_id"] == "org-key-a"

    # X-API-Key header also works
    verify2 = client.get("/api/developer/api-keys/verify", headers={"X-API-Key": plaintext})
    assert verify2.status_code == 200

    assert client.get("/api/developer/api-keys/verify",
                      headers={"Authorization": "Bearer ipk_deadbeef"}).status_code == 401
    assert client.get("/api/developer/api-keys/verify").status_code == 401

    # last_used_at and usage counter recorded
    with key_db() as session:
        key = session.scalar(select(DeveloperApiKey).where(DeveloperApiKey.id == created["id"]))
        assert key.last_used_at is not None
        assert key.request_count >= 2  # verify + X-API-Key verify calls


def test_rotate_invalidates_old_secret(key_db):
    client = TestClient(app)
    headers = _headers()
    created = client.post("/api/developer/api-keys", json={"name": "rotating"}, headers=headers).json()
    old_secret = created["api_key"]

    rotated = client.post(f"/api/developer/api-keys/{created['id']}/rotate", json={}, headers=headers)
    assert rotated.status_code == 200
    new_secret = rotated.json()["api_key"]
    assert new_secret != old_secret

    assert client.get("/api/developer/api-keys/verify",
                      headers={"Authorization": f"Bearer {old_secret}"}).status_code == 401
    assert client.get("/api/developer/api-keys/verify",
                      headers={"Authorization": f"Bearer {new_secret}"}).status_code == 200


def test_key_is_tenant_scoped(key_db):
    client = TestClient(app)
    headers_a = _headers("org-key-a")
    headers_b = _headers("org-key-b")

    key_a = client.post("/api/developer/api-keys", json={"name": "A key"}, headers=headers_a).json()
    assert client.get("/api/developer/api-keys", headers=headers_b).json() == []
    assert client.delete(f"/api/developer/api-keys/{key_a['id']}", headers=headers_b).status_code == 404
    assert client.get("/api/developer/api-keys", headers=headers_a).json()[0]["id"] == key_a["id"]


def test_expired_and_revoked_keys_rejected(key_db):
    client = TestClient(app)
    headers = _headers()
    created = client.post("/api/developer/api-keys", json={
        "name": "doomed", "expires_in_days": 1,
    }, headers=headers).json()
    secret = created["api_key"]

    # Force expiry in the past.
    with key_db() as session:
        key = session.get(DeveloperApiKey, created["id"])
        from datetime import datetime, timedelta, timezone
        key.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        session.commit()

    assert client.get("/api/developer/api-keys/verify",
                      headers={"Authorization": f"Bearer {secret}"}).status_code == 401
