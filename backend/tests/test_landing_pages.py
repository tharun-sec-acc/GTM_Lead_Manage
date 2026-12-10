"""Tests for the Landing Pages & Inbound Acquisition module."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.database import Base, get_db
from app.landing.models import LandingPage, LandingPageEvent
from app.main import app
from app.models import Lead


@pytest.fixture
def landing_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'landing_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    with factory() as session:
        org_a = Organization(id="org-land-a", name="Land Org A", slug="land-a", plan="pro")
        org_b = Organization(id="org-land-b", name="Land Org B", slug="land-b", plan="pro")
        user = User(
            id="user-land-admin",
            email="admin@landing.com",
            hashed_password=hash_password("password123"),
            full_name="Landing Admin",
        )
        mem = OrganizationMember(organization_id=org_a.id, user_id=user.id, role="admin", status="active")
        mem_b = OrganizationMember(organization_id=org_b.id, user_id=user.id, role="admin", status="active")
        session.add_all([org_a, org_b, user, mem, mem_b])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


def _headers(org_id: str = "org-land-a") -> dict[str, str]:
    token, _, _ = create_access_token("user-land-admin", org_id, "admin")
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}


def _payload(**overrides):
    data = {
        "title": "Q4 Product Launch",
        "slug": "q4-launch",
        "sections": [
            {"type": "hero", "heading": "Ship faster", "subheading": "The revenue OS"},
            {"type": "cta", "label": "Get started", "url": "#form"},
        ],
        "seo_title": "Q4 Launch",
        "requires_consent": True,
    }
    data.update(overrides)
    return data


def test_landing_page_crud_and_publish(landing_db):
    client = TestClient(app)
    headers = _headers()

    res = client.post("/api/landing-pages", headers=headers, json=_payload())
    assert res.status_code == 201, res.text
    page = res.json()
    assert page["slug"] == "q4-launch"
    assert page["status"] == "draft"
    assert len(page["sections"]) == 2
    page_id = page["id"]

    # Draft pages are not publicly visible.
    assert client.get("/api/public/landing/q4-launch").status_code == 404

    res = client.post(f"/api/landing-pages/{page_id}/publish", headers=headers)
    assert res.status_code == 200 and res.json()["status"] == "published"

    res = client.get("/api/public/landing/q4-launch")
    assert res.status_code == 200, res.text
    pub = res.json()
    assert pub["title"] == "Q4 Product Launch"
    assert pub["form"] is None

    # Duplicate creates an independent draft.
    res = client.post(f"/api/landing-pages/{page_id}/duplicate", headers=headers)
    assert res.status_code == 201
    assert res.json()["status"] == "draft"
    assert res.json()["slug"] != "q4-launch"

    # Archive removes it from public view.
    res = client.delete(f"/api/landing-pages/{page_id}", headers=headers)
    assert res.status_code == 204
    assert client.get("/api/public/landing/q4-launch").status_code == 404


def test_landing_page_rejects_bad_section(landing_db):
    client = TestClient(app)
    res = client.post(
        "/api/landing-pages",
        headers=_headers(),
        json=_payload(sections=[{"type": "raw_html", "html": "<script>"}]),
    )
    assert res.status_code == 400


def test_landing_page_tenant_isolation(landing_db):
    client = TestClient(app)
    res = client.post("/api/landing-pages", headers=_headers(), json=_payload())
    page_id = res.json()["id"]
    client.post(f"/api/landing-pages/{page_id}/publish", headers=_headers())

    # Org B cannot see, edit or delete org A's page.
    headers_b = _headers("org-land-b")
    assert client.get(f"/api/landing-pages/{page_id}", headers=headers_b).status_code == 404
    assert client.patch(f"/api/landing-pages/{page_id}", headers=headers_b, json={"title": "x"}).status_code == 404
    assert client.delete(f"/api/landing-pages/{page_id}", headers=headers_b).status_code == 404
    assert client.get("/api/landing-pages", headers=headers_b).json() == []


def test_landing_page_public_events_and_submit(landing_db):
    client = TestClient(app)
    headers = _headers()
    res = client.post("/api/landing-pages", headers=headers, json=_payload())
    page_id = res.json()["id"]
    client.post(f"/api/landing-pages/{page_id}/publish", headers=headers)

    # View event increments the counter.
    res = client.post(
        "/api/public/landing/q4-launch/events",
        json={"event_type": "view", "utm": {"utm_source": "newsletter"}, "referrer": "https://x.test"},
    )
    assert res.status_code == 201

    # Submission without consent is rejected.
    res = client.post(
        "/api/public/landing/q4-launch/submit",
        json={"email": "buyer@example.com", "consent": False},
    )
    assert res.status_code == 400

    # Valid submission creates a lead through the shared capture pipeline.
    res = client.post(
        "/api/public/landing/q4-launch/submit",
        json={
            "name": "Ada Buyer",
            "email": "ada@example.com",
            "company": "Example Corp",
            "consent": True,
            "utm": {"utm_source": "newsletter", "utm_campaign": "q4"},
            "landing_page": "/p/q4-launch",
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["status"] == "accepted"

    with landing_db() as session:
        lead = session.scalar(select(Lead).where(Lead.organization_id == "org-land-a"))
        assert lead is not None
        page = session.get(LandingPage, page_id)
        assert page.view_count == 1
        assert page.submission_count == 1
        events = session.scalars(
            select(LandingPageEvent).where(LandingPageEvent.page_id == page_id)
        ).all()
        types = {e.event_type for e in events}
        assert {"view", "submit"} <= types


def test_landing_page_stats(landing_db):
    client = TestClient(app)
    headers = _headers()
    res = client.post("/api/landing-pages", headers=headers, json=_payload())
    page_id = res.json()["id"]
    client.post(f"/api/landing-pages/{page_id}/publish", headers=headers)
    client.post("/api/public/landing/q4-launch/events", json={"event_type": "view"})

    res = client.get(f"/api/landing-pages/{page_id}/stats", headers=headers)
    assert res.status_code == 200
    stats = res.json()
    assert stats["view_count"] == 1
    assert stats["events"]["view"] == 1
