"""Customer, partner and vendor portal tests."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Lead
from app.portals.models import PartnerDealRegistration, PortalMembership, PortalInvitation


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
def client(test_db):
    return TestClient(app)


def register(client, email: str, organization_name: str) -> dict:
    res = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "Password12345!",
            "full_name": email.split("@")[0].title(),
            "organization_name": organization_name,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def add_read_only_member(client, owner: dict, email: str) -> dict:
    invite = client.post(
        "/organizations/members/invite",
        headers=auth(owner["access_token"]),
        json={"email": email, "role": "read_only"},
    )
    assert invite.status_code == 201, invite.text
    token = invite.json()["invite_url"].split("/invite/")[-1]
    accept = client.post(
        "/public/invitations/accept",
        json={"token": token, "full_name": "Viewer", "password": "ViewerPassword123!"},
    )
    assert accept.status_code in (200, 201), accept.text
    login = client.post(
        "/auth/login", json={"email": email, "password": "ViewerPassword123!"}
    )
    assert login.status_code == 200, login.text
    return login.json()


def create_portal(client, owner: dict, portal_type: str = "customer", slug: str | None = None) -> dict:
    res = client.post(
        "/portals",
        headers=auth(owner["access_token"]),
        json={
            "portal_type": portal_type,
            "name": f"{portal_type.title()} Portal",
            "slug": slug or f"{portal_type}-portal",
            "welcome_message": "Welcome",
            "enabled_modules": ["overview"],
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def invite_and_accept(client, owner: dict, portal: dict, email: str, name: str = "Guest") -> dict:
    inv = client.post(
        f"/portals/{portal['id']}/invitations",
        headers=auth(owner["access_token"]),
        json={"email": email, "name": name, "company_name": "Guest Co"},
    )
    assert inv.status_code == 201, inv.text
    body = inv.json()
    assert body["invite_token"]
    preview = client.get(
        f"/public/portals/invitations/{body['id']}",
        params={"token": body["invite_token"]},
    )
    assert preview.status_code == 200, preview.text
    accepted = client.post(
        f"/public/portals/invitations/{body['id']}/accept",
        json={"token": body["invite_token"]},
    )
    assert accepted.status_code == 201, accepted.text
    return accepted.json()


def test_portal_configuration_crud_and_roles(client):
    owner = register(client, "portal-owner@alpha.com", "Portal Alpha")
    viewer = add_read_only_member(client, owner, "portal-viewer@alpha.com")

    forbidden = client.post(
        "/portals",
        headers=auth(viewer["access_token"]),
        json={"portal_type": "customer", "name": "Nope", "slug": "nope"},
    )
    assert forbidden.status_code == 403

    portal = create_portal(client, owner, "customer")
    assert portal["portal_type"] == "customer"
    assert portal["is_active"] is True

    duplicate = client.post(
        "/portals",
        headers=auth(owner["access_token"]),
        json={"portal_type": "customer", "name": "Dup", "slug": "customer-portal"},
    )
    assert duplicate.status_code == 400

    updated = client.patch(
        f"/portals/{portal['id']}",
        headers=auth(owner["access_token"]),
        json={"name": "Client Hub", "enabled_modules": ["tickets", "invoices"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Client Hub"
    assert updated.json()["enabled_modules"] == ["tickets", "invoices"]

    listed = client.get("/portals", headers=auth(viewer["access_token"]))
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    deleted = client.delete(f"/portals/{portal['id']}", headers=auth(owner["access_token"]))
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True


def test_customer_portal_invitation_accept_and_ticket(client, test_db):
    owner = register(client, "cp-owner@alpha.com", "CP Alpha")
    portal = create_portal(client, owner, "customer", "client-hub")
    accepted = invite_and_accept(client, owner, portal, "Customer@Example.com", "Customer One")
    token = accepted["access_token"]
    assert token
    assert "access_token_hash" not in str(accepted["membership"])

    dashboard = client.get(f"/public/portals/access/{token}")
    assert dashboard.status_code == 200, dashboard.text
    data = dashboard.json()
    assert data["portal"]["portal_type"] == "customer"
    assert data["membership"]["email"] == "customer@example.com"
    assert data["summary"]["tickets"] == 0

    ticket = client.post(
        f"/public/portals/access/{token}/tickets",
        json={
            "subject": "Cannot access invoices",
            "description": "The invoice list is empty.",
            "priority": "high",
            "category": "billing",
        },
    )
    assert ticket.status_code == 201, ticket.text
    assert ticket.json()["ticket_number"]

    dashboard = client.get(f"/public/portals/access/{token}").json()
    assert dashboard["summary"]["tickets"] == 1
    assert dashboard["summary"]["open_tickets"] == 1
    assert dashboard["tickets"][0]["subject"] == "Cannot access invoices"

    wrong_type = client.post(
        f"/public/portals/access/{token}/deals",
        json={"company_name": "Wrong Type"},
    )
    assert wrong_type.status_code == 400

    with test_db() as session:
        stored = session.scalar(select(PortalMembership).where(PortalMembership.email == "customer@example.com"))
        assert stored is not None
        assert token not in stored.access_token_hash

    admin_dash = client.get(
        f"/portals/{portal['id']}/dashboard", headers=auth(owner["access_token"])
    )
    assert admin_dash.status_code == 200
    assert admin_dash.json()["summary"]["active_members"] == 1
    assert admin_dash.json()["ticket_count"] == 1


def test_partner_portal_deal_registration_and_approval_creates_lead(client, test_db):
    owner = register(client, "pp-owner@alpha.com", "PP Alpha")
    viewer = add_read_only_member(client, owner, "pp-viewer@alpha.com")
    portal = create_portal(client, owner, "partner", "partner-hub")
    accepted = invite_and_accept(client, owner, portal, "partner@reseller.example", "Partner One")
    token = accepted["access_token"]

    submitted = client.post(
        f"/public/portals/access/{token}/deals",
        json={
            "company_name": "Reseller Prospect Ltd",
            "contact_name": "Rita Rao",
            "contact_email": "rita@prospect.example",
            "contact_phone": "+919800000001",
            "deal_value_cents": 45000000,
            "currency": "INR",
            "notes": "Warm intro from partner",
        },
    )
    assert submitted.status_code == 201, submitted.text
    deal = submitted.json()
    assert deal["status"] == "submitted"
    assert deal["deal_value_cents"] == 45000000

    dashboard = client.get(f"/public/portals/access/{token}").json()
    assert dashboard["summary"]["total_deals"] == 1
    assert dashboard["summary"]["pipeline_value_cents"] == 45000000

    admin_list = client.get(
        "/portals/deals", headers=auth(viewer["access_token"])
    )
    assert admin_list.status_code == 200
    assert len(admin_list.json()) == 1

    forbidden = client.patch(
        f"/portals/deals/{deal['id']}",
        headers=auth(viewer["access_token"]),
        json={"status": "approved"},
    )
    assert forbidden.status_code == 403

    reviewed = client.patch(
        f"/portals/deals/{deal['id']}",
        headers=auth(owner["access_token"]),
        json={"status": "approved", "review_note": "Territory clear"},
    )
    assert reviewed.status_code == 200, reviewed.text
    reviewed_body = reviewed.json()
    assert reviewed_body["status"] == "approved"
    assert reviewed_body["lead_id"]

    with test_db() as session:
        lead = session.get(Lead, reviewed_body["lead_id"])
        assert lead is not None
        assert lead.source == "partner_portal"
        assert lead.company_name == "Reseller Prospect Ltd"

    partner_dash = client.get(f"/public/portals/access/{token}").json()
    assert partner_dash["deals"][0]["status"] == "approved"


def test_vendor_portal_compliance_submission_and_review(client):
    owner = register(client, "vp-owner@alpha.com", "VP Alpha")
    portal = create_portal(client, owner, "vendor", "vendor-hub")
    member = client.post(
        f"/portals/{portal['id']}/members",
        headers=auth(owner["access_token"]),
        json={"email": "vendor@supplier.example", "display_name": "Supplier One", "company_name": "Supplier Co"},
    )
    assert member.status_code == 201, member.text
    token = member.json()["access_token"]

    submitted = client.post(
        f"/public/portals/access/{token}/compliance",
        json={
            "document_type": "gst",
            "document_number": "29AAAAA0000A1Z5",
            "notes": "GST certificate",
        },
    )
    assert submitted.status_code == 201, submitted.text
    submission = submitted.json()
    assert submission["status"] == "submitted"

    dashboard = client.get(f"/public/portals/access/{token}").json()
    assert dashboard["summary"]["total_submissions"] == 1

    reviewed = client.patch(
        f"/portals/compliance/{submission['id']}",
        headers=auth(owner["access_token"]),
        json={"status": "approved", "review_note": "Valid"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "approved"

    admin_dash = client.get(
        f"/portals/{portal['id']}/dashboard", headers=auth(owner["access_token"])
    )
    assert admin_dash.status_code == 200
    assert admin_dash.json()["compliance_counts"]["approved"] == 1


def test_portal_token_revocation_and_tenant_isolation(client):
    owner = register(client, "iso-owner@alpha.com", "Iso Alpha")
    other = register(client, "iso-other@beta.com", "Iso Beta")
    portal = create_portal(client, owner, "customer", "iso-hub")
    accepted = invite_and_accept(client, owner, portal, "iso-client@example.com")
    token = accepted["access_token"]
    membership_id = accepted["membership"]["id"]

    other_view = client.get(f"/portals/{portal['id']}", headers=auth(other["access_token"]))
    assert other_view.status_code == 404
    other_list = client.get("/portals", headers=auth(other["access_token"]))
    assert other_list.status_code == 200
    assert other_list.json() == []

    revoked = client.post(
        f"/portals/members/{membership_id}/revoke",
        headers=auth(owner["access_token"]),
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"

    blocked = client.get(f"/public/portals/access/{token}")
    assert blocked.status_code == 403

    rotated = client.post(
        f"/portals/members/{membership_id}/rotate-token",
        headers=auth(owner["access_token"]),
    )
    assert rotated.status_code == 200
    new_token = rotated.json()["access_token"]
    assert new_token != token
    assert client.get(f"/public/portals/access/{new_token}").status_code == 200
    assert client.get("/public/portals/access/not-a-valid-token-000000").status_code == 404


def test_invitation_is_single_use_and_expired_invitation_is_rejected(client, test_db):
    owner = register(client, "inv-owner@alpha.com", "Inv Alpha")
    portal = create_portal(client, owner, "customer", "inv-hub")
    inv = client.post(
        f"/portals/{portal['id']}/invitations",
        headers=auth(owner["access_token"]),
        json={"email": "once@example.com", "expires_days": 7},
    ).json()
    accepted = client.post(
        f"/public/portals/invitations/{inv['id']}/accept",
        json={"token": inv["invite_token"]},
    )
    assert accepted.status_code == 201
    reused = client.post(
        f"/public/portals/invitations/{inv['id']}/accept",
        json={"token": inv["invite_token"]},
    )
    assert reused.status_code == 403

    from datetime import datetime, timedelta, timezone

    with test_db() as session:
        row = session.get(PortalInvitation, inv["id"])
        row.status = "pending"
        row.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        session.commit()
    expired = client.post(
        f"/public/portals/invitations/{inv['id']}/accept",
        json={"token": inv["invite_token"]},
    )
    assert expired.status_code == 403
