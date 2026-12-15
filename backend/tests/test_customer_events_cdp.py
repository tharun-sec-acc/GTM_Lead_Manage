import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Organization, OrganizationMember, User, now
from app.auth.security import hash_password
from app.database import Base, get_db
from app.main import app
from app.models import Lead

TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture
def db_session():
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_setup(db_session):
    # Org A
    org_a = Organization(name="Org Alpha", slug="org-alpha", plan="enterprise")
    db_session.add(org_a)
    db_session.flush()

    user_a = User(
        email="user_a@alpha.com",
        hashed_password=hash_password("Pass12345!"),
        full_name="User Alpha",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user_a)
    db_session.flush()

    member_a = OrganizationMember(organization_id=org_a.id, user_id=user_a.id, role="admin")
    db_session.add(member_a)

    lead_a = Lead(
        organization_id=org_a.id,
        company_name="Apex Logistics",
        company_key="apex-logistics",
        domain="apexlogistics.com",
        email="cxo@apexlogistics.com",
    )
    db_session.add(lead_a)

    # Org B
    org_b = Organization(name="Org Beta", slug="org-beta", plan="pro")
    db_session.add(org_b)
    db_session.flush()

    user_b = User(
        email="user_b@beta.com",
        hashed_password=hash_password("Pass12345!"),
        full_name="User Beta",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user_b)
    db_session.flush()

    member_b = OrganizationMember(organization_id=org_b.id, user_id=user_b.id, role="admin")
    db_session.add(member_b)

    db_session.commit()

    return {
        "org_a": org_a,
        "user_a": user_a,
        "lead_a": lead_a,
        "org_b": org_b,
        "user_b": user_b,
    }


def login(client, email, password="Pass12345!"):
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_event_cdp_tracking_and_idempotency(client, auth_setup):
    headers_a = login(client, "user_a@alpha.com")

    # 1. Ingest event
    payload = {
        "event_name": "pricing_page_viewed",
        "actor_id": "cxo@apexlogistics.com",
        "lead_id": auth_setup["lead_a"].id,
        "source": "website",
        "properties": {"plan_interest": "enterprise", "time_on_page_sec": 45},
        "idempotency_key": "idemp-001",
    }
    res = client.post("/events/track", json=payload, headers=headers_a)
    assert res.status_code == 201
    data = res.json()
    assert data["event_name"] == "pricing_page_viewed"
    assert data["organization_id"] == auth_setup["org_a"].id
    assert data["properties"]["plan_interest"] == "enterprise"
    event_id = data["id"]

    # 2. Re-send same event with identical idempotency key -> returns existing record
    res_repeat = client.post("/events/track", json=payload, headers=headers_a)
    assert res_repeat.status_code == 201
    assert res_repeat.json()["id"] == event_id


def test_event_batch_ingest_and_types_metrics(client, auth_setup):
    headers_a = login(client, "user_a@alpha.com")

    batch_payload = {
        "events": [
            {"event_name": "demo_requested", "actor_id": "lead1@example.com", "properties": {"team_size": "50+"}},
            {"event_name": "demo_requested", "actor_id": "lead2@example.com", "properties": {"team_size": "100+"}},
            {"event_name": "whitepaper_downloaded", "actor_id": "lead1@example.com", "properties": {"doc": "roi.pdf"}},
        ]
    }
    res = client.post("/events/batch", json=batch_payload, headers=headers_a)
    assert res.status_code == 201
    assert len(res.json()) == 3

    # Query event stream
    stream_res = client.get("/events?event_name=demo_requested", headers=headers_a)
    assert stream_res.status_code == 200
    assert stream_res.json()["total"] == 2

    # Query type metrics
    types_res = client.get("/events/types", headers=headers_a)
    assert types_res.status_code == 200
    types_data = types_res.json()
    assert any(t["event_name"] == "demo_requested" and t["count"] == 2 for t in types_data)
    assert any(t["event_name"] == "whitepaper_downloaded" and t["count"] == 1 for t in types_data)


def test_event_cdp_multi_tenant_isolation(client, auth_setup):
    headers_a = login(client, "user_a@alpha.com")
    headers_b = login(client, "user_b@beta.com")

    # Org A tracks event
    client.post("/events/track", json={"event_name": "confidential_action", "actor_id": "exec@alpha.com"}, headers=headers_a)

    # Org B queries events -> must NOT see Org A events
    res_b = client.get("/events", headers=headers_b)
    assert res_b.status_code == 200
    assert res_b.json()["total"] == 0
    assert len(res_b.json()["events"]) == 0


def test_event_references_are_scoped(client, auth_setup):
    headers = login(client, "user_b@beta.com")
    foreign = {"event_name": "visit", "lead_id": auth_setup["lead_a"].id}
    assert client.post("/events/track", headers=headers, json=foreign).status_code == 404
    for field in ("workflow_id", "campaign_id", "contact_id"):
        payload = {"event_name": "visit", field: "missing"}
        assert client.post("/events/track", headers=headers, json=payload).status_code == 404


def test_delivery_replay_requires_dead_letter_and_owner(client, auth_setup, db_session):
    from app.events.models import WorkflowDelivery
    from app.auth.models import AuditLog
    from sqlalchemy import select

    a = login(client, "user_a@alpha.com")
    response = client.post("/events/track", headers=a, json={
        "lead_id": auth_setup["lead_a"].id, "event_name": "qualified",
    })
    event_id = response.json()["id"]
    path = f"/events/deliveries/{event_id}/replay"
    assert client.post(path, headers=a).status_code == 409
    row = db_session.get(WorkflowDelivery, event_id)
    row.status = "dead"
    db_session.commit()
    b = login(client, "user_b@beta.com")
    assert client.get("/events/deliveries", headers=b).json() == []
    assert client.post(path, headers=b).status_code == 404
    assert client.post(path, headers=a).status_code == 200
    assert client.post(path, headers=a).status_code == 409
    assert db_session.scalar(select(AuditLog).where(AuditLog.resource_id == event_id))


def test_stream_pages_equal_timestamps_and_filters_before_limit(db_session, auth_setup):
    from app.events.models import CustomerEvent
    from app.events.routes import _event_page

    stamp = now()
    org_id = auth_setup["org_a"].id
    for i in range(701):
        db_session.add(CustomerEvent(
            id=f"{i:04}", created_at=stamp, event_time=stamp,
            organization_id=org_id if i < 700 else auth_setup["org_b"].id,
            event_name="match" if i >= 250 else "skip",
        ))
    db_session.commit()
    cursor = (stamp, "")
    seen = []
    for size in (200, 200, 50, 0):
        rows = _event_page(db_session, org_id, cursor, {"match"})
        assert len(rows) == size
        if rows:
            cursor = (rows[-1].created_at, rows[-1].id)
            seen.extend(row.id for row in rows)
    assert seen == [f"{i:04}" for i in range(250, 700)]
