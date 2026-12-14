"""Tests for identity duplicate detection, merge preview/execute/restore."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models import Lead
from app.customer.models import CommunicationIdentity, CustomerFact
from app.customer import merge as merge_svc


@pytest.fixture
def merge_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'merge.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    with factory() as s:
        org = Organization(id="org-m-a", name="Merge A", slug="merge-a",
                           plan="pro")
        org_b = Organization(id="org-m-b", name="Merge B", slug="merge-b",
                             plan="pro")
        user = User(id="user-m-1", email="m@x.com",
                    hashed_password=hash_password("password123"),
                    full_name="Merge Agent")
        s.add_all([
            org, org_b, user,
            OrganizationMember(organization_id=org.id, user_id=user.id,
                               role="admin", status="active"),
            OrganizationMember(organization_id=org_b.id, user_id=user.id,
                               role="admin", status="active"),
            # Duplicate pair in org A: same email.
            Lead(id="lead-m-1", organization_id=org.id,
                 company_name="Acme", company_key="acme",
                 email="sam@acme.com", phone="+15550001111"),
            Lead(id="lead-m-2", organization_id=org.id,
                 company_name="Acme Inc", company_key="acme-inc",
                 email="sam@acme.com", phone="+15559990000"),
            # Unrelated lead in org B (cross-tenant guard).
            Lead(id="lead-m-b", organization_id=org_b.id,
                 company_name="Other", company_key="other",
                 email="sam@acme.com"),
        ])
        s.commit()
    yield factory
    app.dependency_overrides.pop(get_db, None)


def _seed_linked_records(factory):
    """Attach an identity + fact to the source lead."""
    with factory() as s:
        ident = CommunicationIdentity(
            organization_id="org-m-a", channel="email",
            address="sam@acme.com", lead_id="lead-m-2",
            contact_id=None, status="linked")
        fact = CustomerFact(
            organization_id="org-m-a", lead_id="lead-m-2",
            fact_type="requirement", fact_text="Needs SSO",
            status="ai_inferred")
        s.add_all([ident, fact])
        s.commit()
        return ident.id, fact.id


def test_duplicate_candidates_deterministic(merge_db):
    with merge_db() as s:
        cands = merge_svc.duplicate_candidates(s, "org-m-a", "lead-m-1")
        ids = {c["id"] for c in cands}
        assert "lead-m-2" in ids
        hit = next(c for c in cands if c["id"] == "lead-m-2")
        assert hit["deterministic"] is True
        assert any("email" in r for r in hit["reasons"])
        # Cross-tenant lead must never appear.
        assert "lead-m-b" not in ids


def test_merge_preview_and_execute(merge_db):
    ident_id, fact_id = _seed_linked_records(merge_db)
    with merge_db() as s:
        preview = merge_svc.merge_preview(
            s, "org-m-a", "lead-m-1", ["lead-m-2"])
        assert preview["totals"]["identities"] == 1
        assert preview["totals"]["facts"] == 1
        assert not preview["conflicts"]

        result = merge_svc.merge_customer_records(
            s, "org-m-a", "lead-m-1", ["lead-m-2"], actor="user-m-1")
        assert result["audit_id"]

        from app.models import Lead
        survivor = s.get(Lead, "lead-m-1")
        source = s.get(Lead, "lead-m-2")
        assert source.merged_into_id == "lead-m-1"
        assert survivor.email == "sam@acme.com"
        ident = s.get(CommunicationIdentity, ident_id)
        fact = s.get(CustomerFact, fact_id)
        assert ident.lead_id == "lead-m-1"
        assert fact.lead_id == "lead-m-1"


def test_merge_then_restore(merge_db):
    ident_id, _ = _seed_linked_records(merge_db)
    with merge_db() as s:
        result = merge_svc.merge_customer_records(
            s, "org-m-a", "lead-m-1", ["lead-m-2"], actor="user-m-1")
        audit_id = result["audit_id"]

        restored = merge_svc.restore_merge(
            s, "org-m-a", audit_id, actor="user-m-1")
        assert restored["conflicts"] == []
        assert restored["restored"]["records"] >= 2

        from app.models import Lead
        source = s.get(Lead, "lead-m-2")
        assert source.merged_into_id is None
        ident = s.get(CommunicationIdentity, ident_id)
        assert ident.lead_id == "lead-m-2"


def test_merge_cross_tenant_rejected(merge_db):
    with merge_db() as s:
        # Cross-tenant source is surfaced as a conflict, never merged.
        prev = merge_svc.merge_preview(s, "org-m-a", "lead-m-1", ["lead-m-b"])
        assert prev["sources"] == []
        assert prev["conflicts"]
        # Survivor from another org is rejected outright.
        with pytest.raises(LookupError):
            merge_svc.merge_preview(s, "org-m-b", "lead-m-1", ["lead-m-2"])


def test_merge_http_endpoints(merge_db):
    _seed_linked_records(merge_db)
    token, _, _ = create_access_token("user-m-1", "org-m-a", "admin")
    headers = {"Authorization": f"Bearer {token}",
               "X-Organization-Id": "org-m-a"}
    client = TestClient(app)

    r = client.get("/api/customer/leads/lead-m-1/duplicates", headers=headers)
    assert r.status_code == 200
    assert any(c["id"] == "lead-m-2" for c in r.json())

    r = client.post("/api/customer/leads/merge-preview", headers=headers,
                    json={"survivor_lead_id": "lead-m-1",
                          "source_lead_ids": ["lead-m-2"]})
    assert r.status_code == 200, r.text
    assert r.json()["totals"]["identities"] == 1

    r = client.post("/api/customer/leads/merge", headers=headers,
                    json={"survivor_lead_id": "lead-m-1",
                          "source_lead_ids": ["lead-m-2"],
                          "field_overrides": {}})
    assert r.status_code == 200, r.text
    audit_id = r.json()["audit_id"]

    r = client.post(f"/api/customer/merges/{audit_id}/restore",
                    headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["conflicts"] == []
