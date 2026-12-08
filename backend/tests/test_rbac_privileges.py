"""Unit tests for Central Access Control & Privilege Allocation Engine (RBAC)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.auth.permissions import (
    ALL_PERMISSION_KEYS,
    ROLE_PRESETS,
    get_permissions_matrix,
    get_role_default_permissions,
    resolve_effective_permissions,
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "auth_allow_anonymous_fallback", False)
    engine = create_engine(f"sqlite:///{tmp_path / 'rbac.sqlite'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory.begin() as session:
        session.add_all([
            Organization(id="rbac-org", name="RBAC Workspace", slug="rbac-workspace"),
            User(id="owner", email="owner@example.com", hashed_password="unused", full_name="Owner"),
            User(id="rep", email="rep@example.com", hashed_password="unused", full_name="Sales Rep"),
        ])
        session.flush()
        session.add_all([
            OrganizationMember(id="owner-member", organization_id="rbac-org", user_id="owner", role="owner"),
            OrganizationMember(id="rep-member", organization_id="rbac-org", user_id="rep", role="rep"),
        ])

    def override():
        with factory() as session:
            yield session

    token = create_access_token("owner", "rbac-org", "owner")[0]
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_permission_matrix_integrity():
    matrix = get_permissions_matrix()
    assert "modules" in matrix
    assert "role_presets" in matrix
    assert "data_scopes" in matrix
    assert len(matrix["modules"]) == 9
    assert len(ALL_PERMISSION_KEYS) == 35

    # Check preset coverage
    assert "owner" in ROLE_PRESETS
    assert "admin" in ROLE_PRESETS
    assert "manager" in ROLE_PRESETS
    assert "rep" in ROLE_PRESETS
    assert "sdr" in ROLE_PRESETS


def test_effective_permissions_resolution():
    # Rep baseline
    rep_perms = resolve_effective_permissions("rep", None)
    assert rep_perms["crm.view"] is True
    assert rep_perms["crm.delete"] is False
    assert rep_perms["prospecting.google_maps"] is True

    # Rep with custom override to delete
    custom_rep = resolve_effective_permissions("rep", {"crm.delete": True})
    assert custom_rep["crm.delete"] is True


def test_api_permissions_matrix(client):
    res = client.get("/organizations/permissions/matrix")
    assert res.status_code == 200
    data = res.json()
    assert "modules" in data
    assert len(data["modules"]) == 9
    assert data["total_privileges"] == 35


def test_api_my_permissions(client):
    res = client.get("/organizations/my-permissions")
    assert res.status_code == 200
    data = res.json()
    assert "role" in data
    assert "effective_permissions" in data
    assert "data_scope" in data
    assert data["total_count"] == 35


def test_allocate_privileges_flow(client):
    # Fetch members
    members_res = client.get("/organizations/members")
    assert members_res.status_code == 200
    members = members_res.json()
    assert len(members) > 0

    target = next(member for member in members if member["user_id"] == "rep")
    member_id = target["id"]

    # Read current permissions
    perm_res = client.get(f"/organizations/members/{member_id}/permissions")
    assert perm_res.status_code == 200
    perm_data = perm_res.json()
    assert "effective_permissions" in perm_data

    # Update privileges
    update_payload = {
        "role": "custom",
        "data_scope": "own_only",
        "permissions": {
            "crm.view": True,
            "crm.create_edit": True,
            "omnichannel.send_whatsapp": True,
            "prospecting.google_maps": True,
            "prospecting.apollo": True,
        },
    }
    put_res = client.put(f"/organizations/members/{member_id}/permissions", json=update_payload)
    assert put_res.status_code == 200
    updated_data = put_res.json()
    assert updated_data["role"] == "custom"
    assert updated_data["data_scope"] == "own_only"
    assert updated_data["permissions"]["omnichannel.send_whatsapp"] is True
    assert updated_data["effective_permissions"]["omnichannel.send_whatsapp"] is True
