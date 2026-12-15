"""Server-side inbox views, counts, filters, snooze and bulk actions."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token
from app.crm.models import CrmTask
from app.database import Base, get_db
from app.main import app
from app.models import Lead
from app.conversations.models import Conversation, ConversationMessage
from app.telephony.models import CallRecord


@pytest.fixture
def inbox_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'inbox.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    now = datetime.now(timezone.utc)
    with factory() as s:
        org_a = Organization(id="org-in-a", name="Inbox A", slug="inbox-a", plan="pro")
        org_b = Organization(id="org-in-b", name="Inbox B", slug="inbox-b", plan="pro")
        s.add_all([org_a, org_b])
        s.flush()
        s.add_all([
            User(id="user-in-1", email="in1@a.com", hashed_password="x", full_name="Agent One"),
            User(id="user-in-2", email="in2@b.com", hashed_password="x", full_name="Agent B"),
            User(id="user-in-view", email="view@a.com", hashed_password="x", full_name="Viewer"),
            OrganizationMember(organization_id="org-in-a", user_id="user-in-1", role="admin", status="active"),
            OrganizationMember(organization_id="org-in-b", user_id="user-in-2", role="admin", status="active"),
            OrganizationMember(organization_id="org-in-a", user_id="user-in-view", role="read_only", status="active"),
        ])
        s.flush()
        lead_a = Lead(id="lead-in-a", organization_id="org-in-a",
                      company_name="Acme Systems", company_key="acme systems",
                      email="buyer@acme.test", phone="+15550001111")
        lead_b = Lead(id="lead-in-b", organization_id="org-in-a",
                      company_name="Beta Logistics", company_key="beta logistics",
                      email="ops@beta.test", phone="+15550002222")
        s.add_all([lead_a, lead_b])
        s.flush()

        def conv(cid, **kw):
            base = dict(
                id=cid, organization_id="org-in-a", channel="email",
                status="open", priority="normal", unread_count=0,
                tags=[], last_message_at=now, created_at=now, updated_at=now,
            )
            base.update(kw)
            return Conversation(**base)

        c1 = conv("c1", channel="whatsapp", lead_id="lead-in-a",
                  assignee_id="user-in-1", unread_count=1, status="open",
                  tags=["callback_required"], updated_at=now - timedelta(days=10))
        c2 = conv("c2", channel="email", lead_id="lead-in-a",
                  assignee_id="user-in-1", unread_count=0, status="open",
                  updated_at=now - timedelta(hours=6))
        c3 = conv("c3", channel="messenger", status="snoozed",
                  snoozed_until=now + timedelta(days=1))
        c4 = conv("c4", channel="sms", lead_id="lead-in-a", status="resolved",
                  last_message_at=now - timedelta(days=40))
        c5 = conv("c5", channel="email", lead_id="lead-in-b", team="sales",
                  unread_count=2, priority="urgent", tags=["vip"],
                  updated_at=now - timedelta(days=3))
        s.add_all([c1, c2, c3, c4, c5])
        s.flush()
        # Message directions: c1 inbound last, c2 outbound last (waiting customer),
        # c5 inbound last.
        s.add_all([
            ConversationMessage(organization_id="org-in-a", conversation_id="c1",
                                direction="inbound", channel="whatsapp", body="Hi"),
            ConversationMessage(organization_id="org-in-a", conversation_id="c2",
                                direction="outbound", channel="email", body="Following up"),
            ConversationMessage(organization_id="org-in-a", conversation_id="c5",
                                direction="inbound", channel="email", body="Need pricing"),
        ])
        s.add(CrmTask(organization_id="org-in-a", lead_id="lead-in-b",
                      title="Follow up Beta", status="open",
                      due_at=now - timedelta(days=2)))
        s.add(CallRecord(id="call-missed", organization_id="org-in-a",
                         lead_id="lead-in-b", direction="inbound",
                         from_number="+15550002222", to_number="+15550009999",
                         status="no_answer", provider="twilio"))
        # Other organization data must never appear in org A results.
        s.add(Conversation(id="cb1", organization_id="org-in-b", channel="email",
                           status="open", priority="urgent", unread_count=5,
                           tags=["vip"], last_message_at=now))
        s.commit()
    yield factory
    app.dependency_overrides.pop(get_db, None)


def _headers(user="user-in-1", org="org-in-a", role="admin"):
    token, _, _ = create_access_token(user, org, role)
    return {"Authorization": f"Bearer {token}", "X-Organization-Id": org}


def test_inbox_views_counts_and_tenant_isolation(inbox_db):
    client = TestClient(app)
    res = client.get("/inbox/list?limit=50", headers=_headers())
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 5
    assert len(body["items"]) == 5
    counts = body["counts"]["views"]
    assert counts["all"] == 5
    assert counts["mine"] == 2
    assert counts["team"] == 1
    assert counts["unassigned"] == 3
    assert counts["unread"] == 2
    assert counts["waiting_customer"] == 1
    assert counts["waiting_agent"] == 2
    assert counts["snoozed"] == 1
    assert counts["resolved"] == 1
    assert counts["missed_calls"] == 1
    assert counts["callback_required"] == 1
    assert counts["followup_overdue"] == 1
    assert counts["high_priority"] == 1
    assert counts["sla_at_risk"] == 3
    assert body["counts"]["channels"]["email"] == 2

    # Every view endpoint returns the expected conversations.
    def ids(view, extra=""):
        r = client.get(f"/inbox/list?view={view}&limit=50{extra}", headers=_headers())
        assert r.status_code == 200, r.text
        return {item["id"] for item in r.json()["items"]}

    assert ids("mine") == {"c1", "c2"}
    assert ids("team") == {"c5"}
    assert ids("unassigned") == {"c3", "c4", "c5"}
    assert ids("unread") == {"c1", "c5"}
    assert ids("waiting_customer") == {"c2"}
    assert ids("waiting_agent") == {"c1", "c5"}
    assert ids("snoozed") == {"c3"}
    assert ids("resolved") == {"c4"}
    assert ids("missed_calls") == {"c5"}
    assert ids("callback_required") == {"c1"}
    assert ids("followup_overdue") == {"c5"}
    assert ids("high_priority") == {"c5"}
    assert ids("sla_at_risk") == {"c1", "c2", "c5"}

    # Tenant B sees only its own conversation.
    other = client.get("/inbox/list?limit=50", headers=_headers("user-in-2", "org-in-b"))
    assert other.status_code == 200
    assert {i["id"] for i in other.json()["items"]} == {"cb1"}
    assert other.json()["counts"]["views"]["all"] == 1
    assert other.json()["counts"]["views"]["callback_required"] == 0


def test_inbox_filters_sorting_and_pagination(inbox_db):
    client = TestClient(app)
    h = _headers()

    by_channel = client.get("/inbox/list?channel=email", headers=h).json()
    assert {i["id"] for i in by_channel["items"]} == {"c2", "c5"}

    by_tag = client.get("/inbox/list?tag=vip", headers=h).json()
    assert {i["id"] for i in by_tag["items"]} == {"c5"}

    by_assignee = client.get("/inbox/list?assignee_id=user-in-1", headers=h).json()
    assert {i["id"] for i in by_assignee["items"]} == {"c1", "c2"}

    by_query = client.get("/inbox/list?query=Acme", headers=h).json()
    assert {i["id"] for i in by_query["items"]} == {"c1", "c2", "c4"}

    date_from = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    recent_res = client.get("/inbox/list", params={"date_from": date_from}, headers=h)
    assert recent_res.status_code == 200, recent_res.text
    recent = recent_res.json()
    assert "c4" not in {i["id"] for i in recent["items"]}
    assert recent["total"] == 4

    priority_sorted = client.get("/inbox/list?sort=priority&order=desc", headers=h).json()
    assert priority_sorted["items"][0]["id"] == "c5"

    page1 = client.get("/inbox/list?limit=2&page=1", headers=h).json()
    page2 = client.get("/inbox/list?limit=2&page=2", headers=h).json()
    assert page1["total"] == 5 and page1["pages"] == 3
    assert len(page1["items"]) == 2 and len(page2["items"]) == 2
    assert {i["id"] for i in page1["items"]}.isdisjoint({i["id"] for i in page2["items"]})

    bad = client.get("/inbox/list?view=not_a_view", headers=h)
    assert bad.status_code == 400

    counts = client.get("/inbox/filter-counts", headers=h)
    assert counts.status_code == 200
    assert counts.json()["total"] == 5

    viewer = client.get("/inbox/list", headers=_headers("user-in-view", "org-in-a", "read_only"))
    assert viewer.status_code == 200
    assert viewer.json()["total"] == 5


def test_snooze_bulk_actions_and_permissions(inbox_db):
    factory = inbox_db
    client = TestClient(app)
    h = _headers()
    until = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()

    res = client.post("/inbox/c1/snooze", headers=h, json={"snoozed_until": until})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "snoozed"
    assert res.json()["snoozed_until"] is not None

    # PATCH to snoozed without a time is rejected.
    bad = client.patch("/inbox/c2", headers=h, json={"status": "snoozed"})
    assert bad.status_code == 400

    # Unread toggle endpoint.
    unread = client.post("/inbox/c2/unread", headers=h)
    assert unread.status_code == 200
    assert unread.json()["unread_count"] == 1

    bulk = client.post("/inbox/bulk", headers=h, json={
        "conversation_ids": ["c1", "c2"],
        "action": "mark_read",
    })
    assert bulk.status_code == 200, bulk.text
    assert bulk.json()["updated"] == 2

    assign = client.post("/inbox/bulk", headers=h, json={
        "conversation_ids": ["c3"],
        "action": "assign",
        "assignee_id": "user-in-1",
    })
    assert assign.status_code == 200
    assert assign.json()["updated"] == 1

    tag = client.post("/inbox/bulk", headers=h, json={
        "conversation_ids": ["c3"],
        "action": "add_tag",
        "tag": "vip",
    })
    assert tag.status_code == 200

    resolve = client.post("/inbox/bulk", headers=h, json={
        "conversation_ids": ["c1", "c2"],
        "action": "resolve",
    })
    assert resolve.status_code == 200
    with factory() as s:
        assert s.get(Conversation, "c1").status == "resolved"
        assert s.get(Conversation, "c1").snoozed_until is None
        assert s.get(Conversation, "c1").unread_count == 0
        assert s.get(Conversation, "c2").unread_count == 0
        assert s.get(Conversation, "c3").assignee_id == "user-in-1"
        assert "vip" in s.get(Conversation, "c3").tags

    reopen = client.post("/inbox/bulk", headers=h, json={
        "conversation_ids": ["c1"],
        "action": "reopen",
    })
    assert reopen.status_code == 200
    with factory() as s:
        assert s.get(Conversation, "c1").status == "open"

    # Unknown ids in another org are ignored, never modified.
    ignored = client.post("/inbox/bulk", headers=h, json={
        "conversation_ids": ["cb1"],
        "action": "resolve",
    })
    assert ignored.status_code == 200
    assert ignored.json()["updated"] == 0
    with factory() as s:
        assert s.get(Conversation, "cb1").status == "open"

    # Invalid assignee is rejected.
    bad_assign = client.post("/inbox/bulk", headers=h, json={
        "conversation_ids": ["c5"],
        "action": "assign",
        "assignee_id": "user-in-2",
    })
    assert bad_assign.status_code == 400

    # Read-only members cannot change conversations.
    viewer_headers = _headers("user-in-view", "org-in-a", "read_only")
    assert client.post("/inbox/bulk", headers=viewer_headers, json={
        "conversation_ids": ["c5"], "action": "mark_read",
    }).status_code == 403
    assert client.post("/inbox/c5/snooze", headers=viewer_headers, json={
        "snoozed_until": until,
    }).status_code == 403
