"""Configurable AI agents: definitions, real actions, approvals and logs."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agents.models import AIAgentDefinition, AgentActionLog, AgentApproval
from app.crm.models import CrmTask
from app.database import Base, get_db
from app.main import app
from app.models import Lead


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


def make_lead(test_db, org_id: str, company: str = "Acme Logistics") -> str:
    with test_db() as session:
        lead = Lead(
            organization_id=org_id,
            company_name=company,
            company_key=company.lower(),
            email="buyer@acme.example",
            industry="Logistics",
            lifecycle_stage="lead",
        )
        session.add(lead)
        session.commit()
        return lead.id


def make_definition(client, owner: dict, **overrides) -> dict:
    payload = {
        "name": "Follow-up Agent",
        "slug": overrides.pop("slug", "followup-agent"),
        "agent_type": "followup",
        "description": "Handles follow-up actions",
        "system_prompt": "You are a careful sales assistant.",
        "tools": ["create_task", "analyze_pipeline"],
        "requires_approval": False,
        "max_steps": 3,
    }
    payload.update(overrides)
    res = client.post("/agents/definitions", headers=auth(owner["access_token"]), json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def test_agent_action_catalog_and_definition_crud(client):
    owner = register(client, "agent-owner@alpha.com", "Agent Alpha")
    viewer = add_read_only_member(client, owner, "agent-viewer@alpha.com")

    catalog = client.get("/agents/actions", headers=auth(owner["access_token"]))
    assert catalog.status_code == 200
    keys = {item["key"] for item in catalog.json()["actions"]}
    assert {"create_task", "update_lead_stage", "score_lead", "analyze_pipeline", "draft_followup"} <= keys
    assert "handler" not in catalog.text

    forbidden = client.post(
        "/agents/definitions",
        headers=auth(viewer["access_token"]),
        json={"name": "Nope", "slug": "nope"},
    )
    assert forbidden.status_code == 403

    definition = make_definition(client, owner)
    assert definition["tools"] == ["create_task", "analyze_pipeline"]
    assert definition["requires_approval"] is False

    duplicate = client.post(
        "/agents/definitions",
        headers=auth(owner["access_token"]),
        json={"name": "Dup", "slug": "followup-agent"},
    )
    assert duplicate.status_code == 400

    bad_tool = client.post(
        "/agents/definitions",
        headers=auth(owner["access_token"]),
        json={"name": "Bad", "slug": "bad-agent", "tools": ["delete_everything"]},
    )
    assert bad_tool.status_code == 400

    listed = client.get("/agents/definitions", headers=auth(viewer["access_token"]))
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    updated = client.patch(
        f"/agents/definitions/{definition['id']}",
        headers=auth(owner["access_token"]),
        json={"name": "Follow-up Agent v2", "requires_approval": True},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Follow-up Agent v2"
    assert updated.json()["requires_approval"] is True

    deleted = client.delete(
        f"/agents/definitions/{definition['id']}", headers=auth(owner["access_token"])
    )
    assert deleted.status_code == 200
    assert client.get(
        f"/agents/definitions/{definition['id']}", headers=auth(owner["access_token"])
    ).status_code == 404


def test_agent_run_executes_only_enabled_actions(client, test_db):
    owner = register(client, "agent-run@alpha.com", "Agent Run Alpha")
    viewer = add_read_only_member(client, owner, "agent-run-viewer@alpha.com")
    definition = make_definition(client, owner, tools=["create_task", "analyze_pipeline", "update_lead_stage"])
    lead_id = make_lead(test_db, owner["organization"]["id"])

    run = client.post(
        f"/agents/definitions/{definition['id']}/run",
        headers=auth(owner["access_token"]),
        json={
            "prompt": "Create a follow-up task and summarize the pipeline.",
            "actions": [
                {"action": "create_task", "parameters": {"title": "Call Acme buyer", "priority": "high", "lead_id": lead_id}},
                {"action": "analyze_pipeline", "parameters": {}},
            ],
        },
    )
    assert run.status_code == 201, run.text
    body = run.json()
    assert body["status"] == "completed"
    assert [r["action"] for r in body["results"]] == ["create_task", "analyze_pipeline"]
    assert body["results"][1]["result"]["leads"] == 1

    with test_db() as session:
        task = session.scalar(select(CrmTask).where(CrmTask.title == "Call Acme buyer"))
        assert task is not None
        assert task.organization_id == owner["organization"]["id"]
        assert task.priority == "high"
        logs = session.scalars(
            select(AgentActionLog).where(AgentActionLog.run_log_id == body["run_id"])
        ).all()
        assert len(logs) == 2

    logs = client.get(
        f"/agents/action-logs?run_log_id={body['run_id']}", headers=auth(viewer["access_token"])
    )
    assert logs.status_code == 200
    assert len(logs.json()) == 2

    # Action not enabled on this agent is refused.
    narrowed = make_definition(
        client, owner, name="Narrow Agent", slug="narrow-agent", tools=["create_task"]
    )
    denied = client.post(
        f"/agents/definitions/{narrowed['id']}/run",
        headers=auth(owner["access_token"]),
        json={
            "prompt": "Change the lead stage.",
            "actions": [{"action": "update_lead_stage", "parameters": {"lead_id": lead_id, "lifecycle_stage": "sql"}}],
        },
    )
    assert denied.status_code == 403

    # A failing action is recorded, not hidden.
    failed = client.post(
        f"/agents/definitions/{narrowed['id']}/run",
        headers=auth(owner["access_token"]),
        json={
            "prompt": "Create a task without a title.",
            "actions": [{"action": "create_task", "parameters": {}}],
        },
    )
    assert failed.status_code == 201, failed.text
    assert failed.json()["status"] == "completed_with_errors"
    assert failed.json()["results"][0]["status"] == "failed"


def test_agent_run_requires_approval_then_executes_on_approve(client, test_db):
    owner = register(client, "agent-approve@alpha.com", "Agent Approve Alpha")
    viewer = add_read_only_member(client, owner, "agent-approve-viewer@alpha.com")
    definition = make_definition(
        client,
        owner,
        name="Stage Agent",
        slug="stage-agent",
        tools=["update_lead_stage"],
        requires_approval=True,
    )
    lead_id = make_lead(test_db, owner["organization"]["id"])

    run = client.post(
        f"/agents/definitions/{definition['id']}/run",
        headers=auth(owner["access_token"]),
        json={
            "prompt": "Move Acme to SQL.",
            "actions": [{"action": "update_lead_stage", "parameters": {"lead_id": lead_id, "lifecycle_stage": "sql"}}],
        },
    )
    assert run.status_code == 201, run.text
    body = run.json()
    assert body["status"] == "pending_approval"
    assert len(body["approvals"]) == 1
    approval_id = body["approvals"][0]["id"]

    with test_db() as session:
        lead = session.get(Lead, lead_id)
        assert lead.lifecycle_stage == "lead"
        assert session.scalar(
            select(AgentApproval).where(AgentApproval.id == approval_id)
        ).status == "pending"

    viewer_try = client.post(
        f"/agents/approvals/{approval_id}/approve", headers=auth(viewer["access_token"])
    )
    assert viewer_try.status_code == 403

    approved = client.post(
        f"/agents/approvals/{approval_id}/approve",
        headers=auth(owner["access_token"]),
        json={"note": "Looks right"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["approval"]["status"] == "approved"
    assert approved.json()["result"]["lifecycle_stage"] == "sql"

    with test_db() as session:
        lead = session.get(Lead, lead_id)
        assert lead.lifecycle_stage == "sql"
        assert session.scalar(
            select(AgentApproval).where(AgentApproval.id == approval_id)
        ).decided_at is not None

    # Reject path leaves the lead unchanged.
    second = client.post(
        f"/agents/definitions/{definition['id']}/run",
        headers=auth(owner["access_token"]),
        json={
            "prompt": "Move Acme to customer.",
            "actions": [{"action": "update_lead_stage", "parameters": {"lead_id": lead_id, "lifecycle_stage": "customer"}}],
        },
    ).json()
    second_id = second["approvals"][0]["id"]
    rejected = client.post(
        f"/agents/approvals/{second_id}/reject",
        headers=auth(owner["access_token"]),
        json={"note": "Not yet"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["approval"]["status"] == "rejected"

    with test_db() as session:
        assert session.get(Lead, lead_id).lifecycle_stage == "sql"

    # Decided approvals cannot be decided again.
    again = client.post(
        f"/agents/approvals/{second_id}/approve", headers=auth(owner["access_token"])
    )
    assert again.status_code == 400


def test_agent_definitions_and_logs_are_tenant_scoped(client, test_db):
    first = register(client, "agent-first@alpha.com", "Agent First")
    second = register(client, "agent-second@beta.com", "Agent Second")
    definition = make_definition(client, first)

    assert client.get(
        f"/agents/definitions/{definition['id']}", headers=auth(second["access_token"])
    ).status_code == 404
    assert client.get("/agents/definitions", headers=auth(second["access_token"])).json() == []
    assert client.get("/agents/approvals", headers=auth(second["access_token"])).json() == []
    assert client.get("/agents/action-logs", headers=auth(second["access_token"])).json() == []

    # draft_followup produces a draft and does not send anything.
    draft_def = make_definition(
        client, first, name="Draft Agent", slug="draft-agent", tools=["draft_followup"]
    )
    lead_id = make_lead(test_db, first["organization"]["id"])
    run = client.post(
        f"/agents/definitions/{draft_def['id']}/run",
        headers=auth(first["access_token"]),
        json={
            "prompt": "Draft a follow-up.",
            "target_lead_id": lead_id,
            "actions": [{"action": "draft_followup", "parameters": {"context": "Mention the demo"}}],
        },
    )
    assert run.status_code == 201, run.text
    result = run.json()["results"][0]["result"]
    assert result["sent"] is False
    assert "Draft only" in result["note"]
    assert "Acme" in result["subject"]
