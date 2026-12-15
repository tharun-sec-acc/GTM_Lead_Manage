"""Tests for Marketing Automation and Campaign Journeys (Release 5)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token, hash_password
from app.automation.models import (
    AudienceSegment,
    AutomationWorkflow,
    WorkflowApprovalGate,
    WorkflowExecution,
    WorkflowNode,
)
from app.automation import service
from app.crm.models import CrmTask
from app.database import Base, get_db
from app.main import app
from app.models import Lead


@pytest.fixture
def auto_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'automation_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override

    # Seed test organization and user
    with factory() as session:
        org_a = Organization(id="org-auto-a", name="Automation Org A", slug="auto-org-a", plan="growth")
        org_b = Organization(id="org-auto-b", name="Automation Org B", slug="auto-org-b", plan="growth")
        user_mgr = User(
            id="user-auto-mgr",
            email="manager@auto.com",
            hashed_password=hash_password("password123"),
            full_name="Auto Manager",
        )
        user_rep = User(
            id="user-auto-rep",
            email="rep@auto.com",
            hashed_password=hash_password("password123"),
            full_name="Auto Rep",
        )
        mem_mgr = OrganizationMember(organization_id=org_a.id, user_id=user_mgr.id, role="manager", status="active")
        mem_rep = OrganizationMember(organization_id=org_a.id, user_id=user_rep.id, role="rep", status="active")
        
        session.add_all([org_a, org_b, user_mgr, user_rep, mem_mgr, mem_rep])
        session.commit()

    yield factory
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def mgr_client(auto_db):
    token, _, _ = create_access_token("user-auto-mgr", "org-auto-a", "manager")
    return TestClient(app, headers={"Authorization": f"Bearer {token}", "X-Organization-Id": "org-auto-a"})


@pytest.fixture
def rep_client(auto_db):
    token, _, _ = create_access_token("user-auto-rep", "org-auto-a", "rep")
    return TestClient(app, headers={"Authorization": f"Bearer {token}", "X-Organization-Id": "org-auto-a"})


def test_workflow_creation_and_node_graph(mgr_client, auto_db):
    payload = {
        "name": "Inbound Demo Request Journey",
        "description": "Nurtures website leads with high scores and creates sales tasks",
        "trigger_type": "form_submitted",
        "trigger_config": {"form_id": "demo-form-1"},
        "is_active": True,
        "nodes": [
            {
                "id": "node-1",
                "node_type": "trigger",
                "name": "Form Submitted",
                "next_node_id": "node-2",
            },
            {
                "id": "node-2",
                "node_type": "condition",
                "name": "Score >= 50",
                "config": {"field": "score", "comparator": "gte", "value": 50},
                "next_node_id": "node-3",
                "alternate_node_id": "node-4",
            },
            {
                "id": "node-3",
                "node_type": "action",
                "name": "Create VIP Followup Task",
                "action_type": "create_task",
                "config": {"title": "Call high-intent prospect", "task_type": "call"},
            },
            {
                "id": "node-4",
                "node_type": "action",
                "name": "Nurture Low Score",
                "action_type": "update_lifecycle_stage",
                "config": {"lifecycle_stage": "mql"},
            },
        ],
    }

    res = mgr_client.post("/api/automation/workflows", json=payload)
    assert res.status_code == 201
    wf_id = res.json()["id"]

    detail_res = mgr_client.get(f"/api/automation/workflows/{wf_id}")
    assert detail_res.status_code == 200
    data = detail_res.json()
    assert len(data["nodes"]) == 4
    assert data["nodes"][1]["node_type"] == "condition"


def test_workflow_execution_condition_branching(auto_db):
    with auto_db() as session:
        org = session.get(Organization, "org-auto-a")
        lead_high = Lead(
            organization_id=org.id,
            company_name="Apex Motors",
            company_key="apex-motors",
            score=85,
            lifecycle_stage="lead",
        )
        lead_low = Lead(
            organization_id=org.id,
            company_name="Budget Parts",
            company_key="budget-parts",
            score=20,
            lifecycle_stage="lead",
        )
        session.add_all([lead_high, lead_low])
        session.commit()

        wf = service.create_workflow(
            session,
            org,
            name="Score Branching Test",
            trigger_type="manual",
            is_active=True,
            nodes_data=[
                {"id": "n1", "node_type": "trigger", "name": "Start", "next_node_id": "n2"},
                {
                    "id": "n2",
                    "node_type": "condition",
                    "name": "Is Score >= 50",
                    "config": {"field": "score", "comparator": ">=", "value": 50},
                    "next_node_id": "n3_high",
                    "alternate_node_id": "n4_low",
                },
                {
                    "id": "n3_high",
                    "node_type": "action",
                    "name": "High Priority Task",
                    "action_type": "create_task",
                    "config": {"title": "Urgent VIP Followup"},
                },
                {
                    "id": "n4_low",
                    "node_type": "action",
                    "name": "Low Score Nurture",
                    "action_type": "update_lifecycle_stage",
                    "config": {"lifecycle_stage": "nurture"},
                },
            ],
        )

        # 1. Execute for high lead -> should create task
        ex_high = service.start_execution(session, org, wf, lead=lead_high)
        assert ex_high.status == "completed"
        task = session.scalar(select(CrmTask).where(CrmTask.lead_id == lead_high.id))
        assert task is not None
        assert "VIP" in task.title

        # 2. Execute for low lead -> should branch to alternate and update stage
        ex_low = service.start_execution(session, org, wf, lead=lead_low)
        assert ex_low.status == "completed"
        assert lead_low.lifecycle_stage == "nurture"


def test_approval_gate_halts_and_resumes_on_manager_approval(mgr_client, auto_db):
    with auto_db() as session:
        org = session.get(Organization, "org-auto-a")
        lead = Lead(
            organization_id=org.id,
            company_name="Mega Enterprise",
            company_key="mega-enterprise",
            email="ceo@mega.com",
            score=90,
        )
        session.add(lead)
        session.commit()

        wf = service.create_workflow(
            session,
            org,
            name="Executive Outreach with Gate",
            trigger_type="manual",
            is_active=True,
            nodes_data=[
                {"id": "gate-1", "node_type": "approval_gate", "name": "Manager Review Gate", "config": {"action_summary": "Review custom enterprise email proposal"}, "next_node_id": "action-1"},
                {"id": "action-1", "node_type": "action", "name": "Send Enterprise Email", "action_type": "send_email", "config": {"template_name": "executive_pitch"}},
            ],
        )

        ex = service.start_execution(session, org, wf, lead=lead)
        assert ex.status == "waiting_approval"

    # Fetch pending approvals via API
    approvals_res = mgr_client.get("/api/automation/approvals")
    assert approvals_res.status_code == 200
    gates = approvals_res.json()
    assert len(gates) >= 1
    gate_id = gates[0]["id"]
    assert gates[0]["status"] == "pending"

    # Manager approves
    resolve_res = mgr_client.post(f"/api/automation/approvals/{gate_id}/resolve", json={"action": "approve", "decision_note": "Approved by Sales Director"})
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "approved"
    repeated = mgr_client.post(f"/api/automation/approvals/{gate_id}/resolve", json={"action": "reject"})
    assert repeated.json()["status"] == "approved"

    with auto_db() as session:
        refreshed_ex = session.get(WorkflowExecution, ex.id)
        assert refreshed_ex.status == "completed"


def test_audience_segment_filter_evaluation(mgr_client, auto_db):
    with auto_db() as session:
        org = session.get(Organization, "org-auto-a")
        l1 = Lead(organization_id=org.id, company_name="Tata Tech", company_key="tata-tech", industry="Automotive", score=75)
        l2 = Lead(organization_id=org.id, company_name="Mahindra Electric", company_key="mahindra-electric", industry="Automotive", score=60)
        l3 = Lead(organization_id=org.id, company_name="Pharma Corp", company_key="pharma-corp", industry="Healthcare", score=80)
        session.add_all([l1, l2, l3])
        session.commit()

    seg_payload = {
        "name": "Automotive Tier-1 High Intent",
        "description": "Automotive companies with score >= 50",
        "rules": {"industry": "Automotive", "min_score": 50},
    }
    res = mgr_client.post("/api/automation/segments", json=seg_payload)
    assert res.status_code == 201
    assert res.json()["lead_count"] == 2


def test_multi_tenant_isolation_on_automation(mgr_client, auto_db):
    # Org B creates a workflow
    with auto_db() as session:
        org_b = session.get(Organization, "org-auto-b")
        wf_b = service.create_workflow(session, org_b, name="Org B Private Workflow", trigger_type="manual")

    # Org A manager should NOT see Org B's workflow
    list_res = mgr_client.get("/api/automation/workflows")
    assert list_res.status_code == 200
    ids = [item["id"] for item in list_res.json()]
    assert wf_b.id not in ids

    # Org A manager attempting to access Org B's workflow gets 404
    detail_res = mgr_client.get(f"/api/automation/workflows/{wf_b.id}")
    assert detail_res.status_code == 404


def test_role_gates_on_workflow_writes(rep_client):
    # Reps have read-only access to workflows; creating requires manager/admin
    res = rep_client.post("/api/automation/workflows", json={"name": "Rep Illegal Workflow", "trigger_type": "manual"})
    assert res.status_code == 403


def test_http_request_action_with_ssrf_guard(auto_db, monkeypatch):
    """http_request action performs a real bounded HTTP call after URL validation."""
    import httpx
    from app import security_utils
    from app.automation.models import WorkflowExecutionStep

    calls = []

    def handler(request):
        calls.append((request.method, str(request.url), request.headers.get("x-hook")))
        return httpx.Response(200, json={"ok": True})

    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client",
        lambda *a, **k: real_client(transport=httpx.MockTransport(handler), timeout=5),
    )
    monkeypatch.setattr(security_utils, "validate_safe_url", lambda url, **kw: url)

    with auto_db() as session:
        org = session.get(Organization, "org-auto-a")
        lead = Lead(organization_id=org.id, company_name="Hook Co", company_key="hook-co", score=10, lifecycle_stage="lead")
        session.add(lead)
        session.commit()

        wf = service.create_workflow(
            session, org,
            name="Webhook Push",
            trigger_type="manual",
            is_active=True,
            nodes_data=[
                {"id": "n1", "node_type": "trigger", "name": "Start", "next_node_id": "n2"},
                {
                    "id": "n2", "node_type": "action", "name": "POST hook",
                    "action_type": "http_request",
                    "config": {
                        "url": "https://hooks.example.com/lead",
                        "method": "POST",
                        "headers": {"x-hook": "secret", "authorization": "should-not-leak"},
                        "body": {"company": "{{lead.company_name}}"},
                    },
                },
            ],
        )
        ex = service.start_execution(session, org, wf, lead=lead)
        assert ex.status == "completed"

        step = session.scalar(select(WorkflowExecutionStep).where(
            WorkflowExecutionStep.execution_id == ex.id,
            WorkflowExecutionStep.node_id == "n2",
        ))
        assert step.output_data["status"] == "completed"
        assert step.output_data["http_status"] == 200
        assert calls == [("POST", "https://hooks.example.com/lead", "secret")]


def test_http_request_action_rejects_unsafe_url(auto_db, monkeypatch):
    """SSRF-blocked URLs fail the action without any network call."""
    from app import security_utils
    from app.automation.models import WorkflowExecutionStep
    import httpx

    def handler(request):  # pragma: no cover - must never be called
        raise AssertionError("network call attempted for unsafe URL")

    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client",
        lambda *a, **k: real_client(transport=httpx.MockTransport(handler), timeout=5),
    )

    with auto_db() as session:
        org = session.get(Organization, "org-auto-a")
        lead = Lead(organization_id=org.id, company_name="Internal Co", company_key="internal-co", score=10, lifecycle_stage="lead")
        session.add(lead)
        session.commit()

        wf = service.create_workflow(
            session, org,
            name="Bad Hook",
            trigger_type="manual",
            is_active=True,
            nodes_data=[
                {"id": "n1", "node_type": "trigger", "name": "Start", "next_node_id": "n2"},
                {
                    "id": "n2", "node_type": "action", "name": "POST metadata",
                    "action_type": "http_request",
                    "config": {"url": "http://169.254.169.254/latest/meta-data", "method": "GET"},
                },
            ],
        )
        ex = service.start_execution(session, org, wf, lead=lead)
        assert ex.status == "completed"
        step = session.scalar(select(WorkflowExecutionStep).where(
            WorkflowExecutionStep.execution_id == ex.id,
            WorkflowExecutionStep.node_id == "n2",
        ))
        assert step.output_data["status"] == "failed"
        assert "rejected" in step.output_data["error"].lower()


def test_workflow_delivery_survives_crash_and_duplicate(auto_db, monkeypatch):
    from datetime import timedelta
    from app.events import delivery
    from app.events.models import WorkflowDelivery, now
    from app.events.schemas import EventIngest
    from app.events.service import record_event

    monkeypatch.setattr(delivery, "SessionLocal", auto_db)
    with auto_db() as db:
        org = db.get(Organization, "org-auto-a")
        lead = Lead(organization_id=org.id, company_name="Example", company_key="example", score=1)
        db.add(lead)
        service.create_workflow(db, org, "Test event", "qualified", is_active=True,
                                trigger_config={"customer_events_enabled": True},
                                nodes_data=[{"node_type": "action", "action_type": "add_score"}])
        payload = EventIngest(event_name="qualified", lead_id=lead.id, idempotency_key="once")
        rolled_back = record_event(db, org.id, payload).id
        db.rollback()
        assert db.get(WorkflowDelivery, rolled_back) is None
        event_id = record_event(db, org.id, payload).id
        db.commit()
        assert record_event(db, org.id, payload).id == event_id
        db.commit()
        stale = delivery.claim(db)[0]
        db.commit()
        assert not delivery.claim(db)
        db.get(WorkflowDelivery, event_id).due_at = now() - timedelta(seconds=1)
        db.commit()
        lead_id = lead.id

    calls = []
    assert delivery.publish(lambda *args: calls.append(args)) == 1
    assert not delivery.consume(*stale)
    assert delivery.consume(*calls[0])
    assert not delivery.consume(*calls[0])
    with auto_db() as db:
        assert db.get(Lead, lead_id).score == 11
        assert db.get(WorkflowDelivery, event_id).status == "done"
        assert len(db.scalars(select(WorkflowExecution)).all()) == 1


def test_broker_failure_dead_letters_without_payload(auto_db, monkeypatch):
    from app.events import delivery
    from app.events.models import CustomerEvent, WorkflowDelivery

    monkeypatch.setattr(delivery, "SessionLocal", auto_db)
    monkeypatch.setattr(delivery, "MAX_ATTEMPTS", 1)
    with auto_db.begin() as db:
        lead = Lead(organization_id="org-auto-a", company_name="Example", company_key="example")
        db.add(lead)
        db.flush()
        event = CustomerEvent(organization_id=lead.organization_id, event_name="demo", lead_id=lead.id)
        db.add(event)
        db.flush()
        event_id = event.id

    def offline(*args):
        raise ConnectionError("sensitive connection details")

    assert delivery.publish(offline) == 1
    with auto_db() as db:
        row = db.get(WorkflowDelivery, event_id)
        assert row.status == "dead" and row.last_error == "ConnectionError"
        assert delivery.backlog(db) == ({"pending": 0, "leased": 0, "dead": 1}, 0)
        assert not delivery.claim(db)


def test_delay_resumes_once_after_session_restart(auto_db):
    from datetime import timedelta
    from app.automation.models import now
    with auto_db() as db:
        org = db.get(Organization, "org-auto-a")
        lead = Lead(organization_id=org.id, company_name="Example", company_key="example", score=10)
        db.add(lead)
        workflow = service.create_workflow(db, org, "Delayed", "manual", is_active=True, nodes_data=[
            {"id": "wait", "node_type": "delay", "config": {"delay_seconds": 90}, "next_node_id": "score"},
            {"id": "score", "node_type": "action", "action_type": "add_score"},
        ])
        execution = service.start_execution(db, org, workflow, lead)
        assert not service.resume_due_execution(db, execution.id)
        execution.next_step_at = now() - timedelta(seconds=1)
        db.commit()
    with auto_db.begin() as db:
        assert service.resume_due_execution(db, execution.id)
    with auto_db.begin() as db:
        assert not service.resume_due_execution(db, execution.id)
        assert db.get(Lead, lead.id).score == 20
        assert db.get(WorkflowExecution, execution.id).status == "completed"
