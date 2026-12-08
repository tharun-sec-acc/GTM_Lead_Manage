import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, User
from app.automation.models import AutomationWorkflow, WorkflowExecution, WorkflowNode
from app.automation.service import start_execution, create_workflow
from app.customers.models import SupportTicket
from app.crm.models import Opportunity, Pipeline, PipelineStage
from app.database import Base
from app.models import Lead


@pytest.fixture
def crm_aware_env(tmp_path):
    db_file = tmp_path / "crm_aware_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSession() as session:
        org = Organization(id="org-crm-1", name="Apex Industrial Corp", slug="apex-ind")
        user = User(
            id="usr-crm-1",
            email="sales@apex.com",
            hashed_password="hash",
            full_name="Sales Executive",
            is_active=True,
        )
        lead = Lead(
            id="lead-crm-1",
            organization_id=org.id,
            company_name="Titan Machining",
            company_key="titan-machining",
            email="procurement@titanmachining.com",
            phone="+919988776655",
            lifecycle_stage="lead",
        )
        session.add_all([org, user, lead])
        session.commit()

    return TestingSession, "org-crm-1", "usr-crm-1", "lead-crm-1"


def test_automation_pauses_when_active_urgent_support_ticket_exists(crm_aware_env):
    SessionLocal, org_id, user_id, lead_id = crm_aware_env

    with SessionLocal() as session:
        org = session.get(Organization, org_id)

        # 1. Create a workflow with an outreach email action
        workflow = create_workflow(
            session=session,
            organization=org,
            name="Cold Outreach Sequence",
            trigger_type="lead_created",
            is_active=True,
            nodes_data=[
                {
                    "id": "node-trigger",
                    "node_type": "trigger",
                    "name": "Start",
                    "next_node_id": "node-action-email",
                },
                {
                    "id": "node-action-email",
                    "node_type": "action",
                    "name": "Dispatch Cold Email",
                    "action_type": "send_email",
                    "config": {"template_id": "intro_pitch"},
                    "next_node_id": None,
                },
            ],
        )

        # 2. Add an URGENT support ticket for this customer
        ticket = SupportTicket(
            organization_id=org.id,
            ticket_number="TCK-9901",
            lead_id=lead_id,
            contact_email="procurement@titanmachining.com",
            subject="Defective hydraulic valve on delivered lathe",
            description="Production line halted due to leakage.",
            category="hardware",
            priority="urgent",
            status="open",
        )
        session.add(ticket)
        session.commit()

        # 3. Enroll lead in workflow
        lead = session.get(Lead, lead_id)
        execution = start_execution(session, org, workflow, lead=lead)

        # 4. Verify that CRM safety guard paused the execution to avoid tone-deaf cold email!
        assert execution.status == "paused_crm_context"
        assert "URGENT support ticket" in execution.error_message
        assert "TCK-9901" in execution.error_message


def test_automation_pauses_when_deal_is_won(crm_aware_env):
    SessionLocal, org_id, user_id, lead_id = crm_aware_env

    with SessionLocal() as session:
        org = session.get(Organization, org_id)

        # 1. Create a workflow with outreach action
        workflow = create_workflow(
            session=session,
            organization=org,
            name="Nurture Email Workflow",
            trigger_type="lead_created",
            is_active=True,
            nodes_data=[
                {
                    "id": "node-trg",
                    "node_type": "trigger",
                    "name": "Trigger",
                    "next_node_id": "node-email",
                },
                {
                    "id": "node-email",
                    "node_type": "action",
                    "name": "Send Sales Email",
                    "action_type": "send_email",
                    "config": {},
                },
            ],
        )

        # 2. Pipeline and Closed/Won Deal
        pipeline = Pipeline(organization_id=org.id, name="Sales Pipeline")
        session.add(pipeline)
        session.flush()

        stage = PipelineStage(pipeline_id=pipeline.id, name="Closed Won", is_won=True)
        session.add(stage)
        session.flush()

        deal = Opportunity(
            organization_id=org.id,
            pipeline_id=pipeline.id,
            stage_id=stage.id,
            lead_id=lead_id,
            name="Titan Annual Contract",
            amount_cents=5000000,
            status="won",
        )
        session.add(deal)
        session.commit()

        # 3. Enroll lead
        lead = session.get(Lead, lead_id)
        execution = start_execution(session, org, workflow, lead=lead)

        # 4. Verify safety guard prevented redundant sales outreach
        assert execution.status == "paused_crm_context"
        assert "already closed/won" in execution.error_message
