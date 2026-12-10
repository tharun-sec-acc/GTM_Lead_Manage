"""FastAPI routes for Marketing Automation and Campaign Journeys (Release 5)."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.automation import service
from app.automation.models import (
    AudienceSegment,
    AutomationWorkflow,
    WorkflowApprovalGate,
    WorkflowExecution,
)
from app.automation.schemas import (
    ApprovalResolveRequest,
    SegmentCreate,
    TestRunRequest,
    WorkflowCreate,
    WorkflowUpdate,
)
from app.database import get_db
from app.models import Lead

router = APIRouter(prefix="/automation", tags=["Marketing Automation & Journeys"])


# ---------------------------------------------------------------------------
# Workflows
# ---------------------------------------------------------------------------

@router.get("/workflows")
def list_workflows(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    workflows = service.list_workflows(session, ctx.organization)
    return [
        {
            "id": wf.id,
            "name": wf.name,
            "description": wf.description,
            "status": wf.status,
            "trigger_type": wf.trigger_type,
            "trigger_config": wf.trigger_config,
            "is_active": wf.is_active,
            "enrolled_count": wf.enrolled_count,
            "completed_count": wf.completed_count,
            "node_count": len(wf.nodes),
            "created_at": wf.created_at.isoformat(),
            "updated_at": wf.updated_at.isoformat(),
        }
        for wf in workflows
    ]


@router.post("/workflows", status_code=status.HTTP_201_CREATED)
def create_workflow(
    data: WorkflowCreate,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    nodes_dicts = [n.model_dump() for n in data.nodes]
    wf = service.create_workflow(
        session,
        ctx.organization,
        name=data.name,
        trigger_type=data.trigger_type,
        description=data.description,
        trigger_config=data.trigger_config,
        is_active=data.is_active,
        nodes_data=nodes_dicts,
    )
    return {"id": wf.id, "name": wf.name, "status": wf.status, "is_active": wf.is_active}


@router.get("/workflows/{workflow_id}")
def get_workflow_detail(
    workflow_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    wf = service.get_workflow(session, ctx.organization, workflow_id)
    if not wf:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow not found.")

    return {
        "id": wf.id,
        "name": wf.name,
        "description": wf.description,
        "status": wf.status,
        "trigger_type": wf.trigger_type,
        "trigger_config": wf.trigger_config,
        "entry_node_id": wf.entry_node_id,
        "is_active": wf.is_active,
        "enrolled_count": wf.enrolled_count,
        "completed_count": wf.completed_count,
        "created_at": wf.created_at.isoformat(),
        "updated_at": wf.updated_at.isoformat(),
        "nodes": [
            {
                "id": n.id,
                "node_type": n.node_type,
                "name": n.name,
                "action_type": n.action_type,
                "config": n.config,
                "next_node_id": n.next_node_id,
                "alternate_node_id": n.alternate_node_id,
                "position_x": n.position_x,
                "position_y": n.position_y,
            }
            for n in wf.nodes
        ],
    }


@router.put("/workflows/{workflow_id}")
def update_workflow(
    workflow_id: str,
    data: WorkflowUpdate,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    wf = service.get_workflow(session, ctx.organization, workflow_id)
    if not wf:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow not found.")

    updates = data.model_dump(exclude_unset=True)
    if "nodes" in updates and updates["nodes"] is not None:
        updates["nodes"] = [n.model_dump() if hasattr(n, "model_dump") else n for n in updates["nodes"]]

    updated = service.update_workflow(session, ctx.organization, wf, updates)
    return {"id": updated.id, "name": updated.name, "status": updated.status, "is_active": updated.is_active}


@router.delete("/workflows/{workflow_id}")
def delete_workflow(
    workflow_id: str,
    ctx: TenantContext = Depends(require_role("admin")),
    session: Session = Depends(get_db),
):
    wf = service.get_workflow(session, ctx.organization, workflow_id)
    if not wf:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow not found.")
    service.delete_workflow(session, ctx.organization, wf)
    return {"message": "Workflow deleted successfully."}


@router.post("/workflows/{workflow_id}/activate")
def activate_workflow(
    workflow_id: str,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    wf = service.get_workflow(session, ctx.organization, workflow_id)
    if not wf:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow not found.")
    updated = service.update_workflow(session, ctx.organization, wf, {"is_active": True})
    return {"id": updated.id, "is_active": True, "status": "active"}


@router.post("/workflows/{workflow_id}/pause")
def pause_workflow(
    workflow_id: str,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    wf = service.get_workflow(session, ctx.organization, workflow_id)
    if not wf:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow not found.")
    updated = service.update_workflow(session, ctx.organization, wf, {"is_active": False})
    return {"id": updated.id, "is_active": False, "status": "paused"}


@router.post("/workflows/{workflow_id}/test-run")
def test_run_workflow(
    workflow_id: str,
    data: TestRunRequest,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    wf = service.get_workflow(session, ctx.organization, workflow_id)
    if not wf:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow not found.")

    lead = session.get(Lead, data.lead_id)
    if not lead or lead.organization_id != ctx.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead not found in this organization.")

    execution = service.start_execution(session, ctx.organization, wf, lead=lead, context={"trigger": "manual_test"})
    return {
        "execution_id": execution.id,
        "status": execution.status,
        "started_at": execution.started_at.isoformat(),
        "steps_count": len(execution.steps),
    }


# ---------------------------------------------------------------------------
# Executions & Approvals
# ---------------------------------------------------------------------------

@router.get("/executions")
def list_executions(
    workflow_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    query = select(WorkflowExecution).where(WorkflowExecution.organization_id == ctx.org_id)
    if workflow_id:
        query = query.where(WorkflowExecution.workflow_id == workflow_id)
    executions = session.scalars(query.order_by(WorkflowExecution.started_at.desc()).limit(limit)).all()

    return [
        {
            "id": ex.id,
            "workflow_id": ex.workflow_id,
            "lead_id": ex.lead_id,
            "status": ex.status,
            "current_node_id": ex.current_node_id,
            "started_at": ex.started_at.isoformat(),
            "completed_at": ex.completed_at.isoformat() if ex.completed_at else None,
            "steps_count": len(ex.steps),
        }
        for ex in executions
    ]


@router.get("/executions/{execution_id}")
def get_execution_detail(
    execution_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    ex = session.scalar(
        select(WorkflowExecution).where(
            WorkflowExecution.organization_id == ctx.org_id,
            WorkflowExecution.id == execution_id,
        )
    )
    if not ex:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Execution not found.")

    return {
        "id": ex.id,
        "workflow_id": ex.workflow_id,
        "lead_id": ex.lead_id,
        "status": ex.status,
        "started_at": ex.started_at.isoformat(),
        "completed_at": ex.completed_at.isoformat() if ex.completed_at else None,
        "steps": [
            {
                "id": s.id,
                "node_id": s.node_id,
                "node_type": s.node_type,
                "status": s.status,
                "output_data": s.output_data,
                "executed_at": s.executed_at.isoformat(),
            }
            for s in ex.steps
        ],
    }


@router.get("/approvals")
def list_approval_gates(
    pending_only: bool = True,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    gates = service.list_approval_gates(session, ctx.organization, pending_only=pending_only)
    return [
        {
            "id": g.id,
            "execution_id": g.execution_id,
            "action_type": g.action_type,
            "summary": g.summary,
            "proposed_payload": g.proposed_payload,
            "status": g.status,
            "decision_note": g.decision_note,
            "created_at": g.created_at.isoformat(),
            "resolved_at": g.resolved_at.isoformat() if g.resolved_at else None,
        }
        for g in gates
    ]


@router.post("/approvals/{gate_id}/resolve")
def resolve_approval_gate(
    gate_id: str,
    data: ApprovalResolveRequest,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    try:
        gate = service.resolve_approval_gate(
            session,
            ctx.organization,
            ctx.user,
            gate_id,
            decision=data.action,
            note=data.decision_note,
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    return {"id": gate.id, "status": gate.status, "resolved_at": gate.resolved_at.isoformat() if gate.resolved_at else None}


# ---------------------------------------------------------------------------
# Audience Segments
# ---------------------------------------------------------------------------

@router.get("/segments")
def list_segments(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    segments = service.list_segments(session, ctx.organization)
    return [
        {
            "id": seg.id,
            "name": seg.name,
            "description": seg.description,
            "rules": seg.rules,
            "lead_count": seg.lead_count_cached,
            "created_at": seg.created_at.isoformat(),
            "updated_at": seg.updated_at.isoformat(),
        }
        for seg in segments
    ]


@router.post("/segments", status_code=status.HTTP_201_CREATED)
def create_segment(
    data: SegmentCreate,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    seg = service.create_segment(
        session,
        ctx.organization,
        name=data.name,
        rules=data.rules,
        description=data.description,
    )
    return {
        "id": seg.id,
        "name": seg.name,
        "lead_count": seg.lead_count_cached,
    }


@router.post("/executions/{execution_id}/replay")
def replay_failed_execution(
    execution_id: str,
    ctx: TenantContext = Depends(require_role("rep")),
    session: Session = Depends(get_db),
):
    """Safely replays a failed/dead-letter automation execution for the active tenant."""
    execution = session.scalar(
        select(WorkflowExecution).where(
            WorkflowExecution.id == execution_id,
            WorkflowExecution.organization_id == ctx.org_id,
        )
    )
    if not execution:
        raise HTTPException(status_code=404, detail="Workflow execution not found.")
    wf = session.scalar(
        select(AutomationWorkflow).where(
            AutomationWorkflow.id == execution.workflow_id,
            AutomationWorkflow.organization_id == ctx.org_id,
        )
    )
    if not wf:
        raise HTTPException(status_code=404, detail="Parent workflow not found.")

    from app.models import Lead

    lead = session.get(Lead, execution.lead_id) if execution.lead_id else None
    replayed = service.start_execution(
        session,
        ctx.organization,
        wf,
        lead=lead,
        context=dict(execution.context_data or {}),
    )
    session.commit()
    return {
        "status": "replayed",
        "original_execution_id": execution_id,
        "new_execution_id": replayed.id,
        "execution_status": replayed.status,
    }


@router.get("/executions/{execution_id}/debug")
def debug_workflow_execution(
    execution_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Step-level input/output inspector for automation workflow debugging."""
    from app.automation.models import WorkflowExecutionStep

    execution = session.scalar(
        select(WorkflowExecution).where(
            WorkflowExecution.id == execution_id,
            WorkflowExecution.organization_id == ctx.org_id,
        )
    )
    if not execution:
        raise HTTPException(status_code=404, detail="Workflow execution not found.")
    steps = session.scalars(
        select(WorkflowExecutionStep)
        .where(WorkflowExecutionStep.execution_id == execution.id)
        .order_by(WorkflowExecutionStep.executed_at.asc())
    ).all()
    return {
        "execution_id": execution.id,
        "workflow_id": execution.workflow_id,
        "status": execution.status,
        "context_data": execution.context_data,
        "error_message": execution.error_message,
        "steps": [
            {
                "id": s.id,
                "node_id": s.node_id,
                "node_type": s.node_type,
                "status": s.status,
                "input_data": s.input_data,
                "output_data": s.output_data,
                "error_message": s.error_message,
            }
            for s in steps
        ],
    }
