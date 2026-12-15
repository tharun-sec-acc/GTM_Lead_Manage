"""Marketing Automation & Campaign Journeys Engine (Release 5).

Handles visual workflow graphs, event trigger matching, step-by-step node execution,
conditional branching, timed delays, human approval gates, and multi-channel actions.
"""
from datetime import datetime, timedelta, timezone
from typing import Any
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.models import Organization, User
from app.automation.models import (
    AudienceSegment,
    AutomationWorkflow,
    WorkflowApprovalGate,
    WorkflowExecution,
    WorkflowExecutionStep,
    WorkflowNode,
    new_id,
    now,
)
from app.conversations.models import ChannelConsent
from app.crm.models import CrmTask
from app.models import Lead


# ---------------------------------------------------------------------------
# Workflow CRUD
# ---------------------------------------------------------------------------

def list_workflows(session: Session, organization: Organization) -> list[AutomationWorkflow]:
    return list(
        session.scalars(
            select(AutomationWorkflow)
            .where(AutomationWorkflow.organization_id == organization.id)
            .order_by(AutomationWorkflow.created_at.desc())
        ).all()
    )


def get_workflow(session: Session, organization: Organization, workflow_id: str) -> AutomationWorkflow | None:
    return session.scalar(
        select(AutomationWorkflow).where(
            AutomationWorkflow.organization_id == organization.id,
            AutomationWorkflow.id == workflow_id,
        )
    )


def create_workflow(
    session: Session,
    organization: Organization,
    name: str,
    trigger_type: str,
    description: str | None = None,
    trigger_config: dict[str, Any] | None = None,
    is_active: bool = False,
    nodes_data: list[dict[str, Any]] | None = None,
) -> AutomationWorkflow:
    workflow = AutomationWorkflow(
        organization_id=organization.id,
        name=name.strip(),
        description=description.strip() if description else None,
        status="active" if is_active else "draft",
        trigger_type=trigger_type,
        trigger_config=trigger_config or {},
        is_active=is_active,
    )
    session.add(workflow)
    session.flush()

    if nodes_data:
        nodes = []
        for nd in nodes_data:
            node = WorkflowNode(
                id=nd.get("id") or new_id(),
                workflow_id=workflow.id,
                node_type=nd["node_type"],
                name=nd.get("name", "Step"),
                action_type=nd.get("action_type"),
                config=nd.get("config", {}),
                next_node_id=nd.get("next_node_id"),
                alternate_node_id=nd.get("alternate_node_id"),
                position_x=nd.get("position_x", 0),
                position_y=nd.get("position_y", 0),
            )
            session.add(node)
            nodes.append(node)
        session.flush()
        if nodes:
            workflow.entry_node_id = nodes[0].id

    session.commit()
    session.refresh(workflow)
    return workflow


def update_workflow(
    session: Session,
    organization: Organization,
    workflow: AutomationWorkflow,
    updates: dict[str, Any],
) -> AutomationWorkflow:
    if "name" in updates and updates["name"]:
        workflow.name = updates["name"].strip()
    if "description" in updates:
        workflow.description = updates["description"].strip() if updates["description"] else None
    if "trigger_type" in updates and updates["trigger_type"]:
        workflow.trigger_type = updates["trigger_type"]
    if "trigger_config" in updates and updates["trigger_config"] is not None:
        workflow.trigger_config = updates["trigger_config"]
    if "is_active" in updates and updates["is_active"] is not None:
        workflow.is_active = updates["is_active"]
        workflow.status = "active" if updates["is_active"] else "paused"

    if "nodes" in updates and updates["nodes"] is not None:
        # Replace existing nodes
        for node in list(workflow.nodes):
            session.delete(node)
        session.flush()

        new_nodes = []
        for nd in updates["nodes"]:
            node = WorkflowNode(
                id=nd.get("id") or new_id(),
                workflow_id=workflow.id,
                node_type=nd["node_type"],
                name=nd.get("name", "Step"),
                action_type=nd.get("action_type"),
                config=nd.get("config", {}),
                next_node_id=nd.get("next_node_id"),
                alternate_node_id=nd.get("alternate_node_id"),
                position_x=nd.get("position_x", 0),
                position_y=nd.get("position_y", 0),
            )
            session.add(node)
            new_nodes.append(node)
        session.flush()
        if new_nodes:
            workflow.entry_node_id = new_nodes[0].id

    workflow.updated_at = now()
    session.commit()
    session.refresh(workflow)
    return workflow


def delete_workflow(session: Session, organization: Organization, workflow: AutomationWorkflow) -> None:
    session.delete(workflow)
    session.commit()


# ---------------------------------------------------------------------------
# Workflow Execution Engine
# ---------------------------------------------------------------------------

def start_execution(
    session: Session,
    organization: Organization,
    workflow: AutomationWorkflow,
    lead: Lead | None = None,
    context: dict[str, Any] | None = None,
) -> WorkflowExecution:
    """Enroll a lead or opportunity into a workflow and advance the first node."""
    if workflow.organization_id != organization.id or (lead and lead.organization_id != organization.id):
        raise LookupError("Workflow resource not found.")
    from app.observability import metrics as obs_metrics
    from app.observability.spans import business_span

    import time as _time
    _start = _time.monotonic()
    _outcome = "success"
    ctx = dict(context or {})
    if lead:
        ctx["lead"] = {
            "id": lead.id,
            "company_name": lead.company_name,
            "email": lead.email,
            "score": lead.score or 0,
            "lifecycle_stage": lead.lifecycle_stage,
            "source": lead.source,
        }

    ctx["_graph_version"] = graph_version(workflow)
    execution = WorkflowExecution(
        organization_id=organization.id,
        workflow_id=workflow.id,
        lead_id=lead.id if lead else None,
        current_node_id=workflow.entry_node_id,
        status="running",
        context_data=ctx,
        started_at=now(),
    )
    session.add(execution)
    workflow.enrolled_count += 1
    session.flush()

    # Process first and subsequent synchronous steps
    step_count = 0
    try:
        with business_span(
            "workflow.execution",
            module="automation",
            operation="execute",
            attributes={"workflow.id": workflow.id, "workflow.trigger": getattr(workflow, "trigger_type", "") or ""},
        ) as _span:
            while execution.status == "running" and execution.current_node_id and step_count < 30:
                step_count += 1
                _execute_node(session, organization, execution)
            _span.set_attribute("workflow.final_status", str(execution.status)[:32])
            _span.set_attribute("workflow.steps", step_count)
            if execution.status not in {"completed", "waiting_delay", "waiting_approval", "paused_crm_context"}:
                _outcome = "failure"
    except Exception:
        _outcome = "failure"
        raise
    finally:
        obs_metrics.workflow_executions.add(1, {"outcome": _outcome})
        obs_metrics.workflow_node_duration.record(_time.monotonic() - _start, {"node_type": "execution", "outcome": _outcome})

    session.commit()
    session.refresh(execution)
    return execution


def _check_crm_safety_guards(
    session: Session,
    organization: Organization,
    execution: WorkflowExecution,
    node: WorkflowNode,
) -> str | None:
    """Check whether active deals or open support tickets warrant pausing automated outreach."""
    if not execution.lead_id or node.node_type != "action":
        return None

    action_type = node.action_type or (node.config or {}).get("action_type")
    # Safeguard outbound communications
    if action_type not in ("send_email", "send_whatsapp", "send_sms", "create_outreach_sequence"):
        return None

    # 1. Active Support Ticket guard (Avoid tone-deaf emails while customer has urgent issue)
    try:
        from app.customers.models import SupportTicket
        urgent_ticket = session.scalar(
            select(SupportTicket).where(
                SupportTicket.organization_id == organization.id,
                SupportTicket.lead_id == execution.lead_id,
                SupportTicket.status.in_(["open", "pending"]),
                SupportTicket.priority.in_(["high", "urgent"]),
            )
        )
        if urgent_ticket:
            return f"Auto-paused: Active {urgent_ticket.priority.upper()} support ticket ({urgent_ticket.ticket_number}: '{urgent_ticket.subject}') is currently unresolved."
    except Exception:
        pass

    # 2. Advanced Deal Negotiation / Won Deal guard (Sales rep is actively closing or deal is won)
    try:
        from app.crm.models import Opportunity
        active_opp = session.scalar(
            select(Opportunity).where(
                Opportunity.organization_id == organization.id,
                Opportunity.lead_id == execution.lead_id,
                Opportunity.status == "won",
            )
        )
        if active_opp:
            return f"Auto-paused: Customer deal '{active_opp.name}' is already closed/won."
    except Exception:
        pass

    return None


def _execute_node(
    session: Session,
    organization: Organization,
    execution: WorkflowExecution,
) -> None:
    """Instrumented wrapper — one span + duration metric per node visit."""
    import time as _time

    from app.observability import metrics as obs_metrics
    from app.observability.spans import business_span

    node = session.get(WorkflowNode, execution.current_node_id)
    if node and node.workflow_id != execution.workflow_id:
        raise LookupError("Workflow node not found.")
    node_type = node.node_type if node else "unknown"
    start = _time.monotonic()
    outcome = "success"
    try:
        with business_span(
            f"workflow.node.{node_type}",
            module="automation",
            operation="node",
            attributes={
                "workflow.node_type": node_type,
                "workflow.action_type": (node.action_type or "")[:64] if node else "",
            },
        ):
            _execute_node_impl(session, organization, execution)
    except Exception:
        outcome = "failure"
        raise
    finally:
        obs_metrics.workflow_node_duration.record(
            _time.monotonic() - start,
            {"node_type": node_type, "outcome": outcome},
        )


def _execute_node_impl(
    session: Session,
    organization: Organization,
    execution: WorkflowExecution,
) -> None:
    """Execute the current node of an execution with safeguards against runaway loops."""
    node = session.get(WorkflowNode, execution.current_node_id)
    if not node:
        execution.status = "completed"
        execution.completed_at = now()
        execution.workflow.completed_count += 1
        return

    node_type = node.node_type
    config = node.config or {}

    # Check CRM safety guards for communications
    guard_reason = _check_crm_safety_guards(session, organization, execution, node)
    if guard_reason:
        execution.status = "paused_crm_context"
        execution.error_message = guard_reason
        _record_step(
            session,
            execution,
            node.id,
            node_type,
            "paused",
            config,
            {"safety_guard_triggered": True, "reason": guard_reason},
        )
        return

    # 1. TRIGGER node: purely informational entry point
    if node_type == "trigger":
        _record_step(session, execution, node.id, node_type, "success", {}, {"message": "Trigger satisfied"})
        execution.current_node_id = node.next_node_id

    # 2. DELAY node: pause execution until future timestamp
    elif node_type == "delay":
        seconds = int(config.get("delay_seconds", 0))
        if seconds > 0:
            execution.status = "waiting_delay"
            execution.next_step_at = now() + timedelta(seconds=seconds)
            _record_step(session, execution, node.id, node_type, "waiting", config, {"delay_until": execution.next_step_at.isoformat()})
            return
        else:
            execution.current_node_id = node.next_node_id

    # 3. CONDITION node: evaluate rules and branch
    elif node_type == "condition":
        field = config.get("field", "score")
        comparator = config.get("comparator", "gte")
        target_value = config.get("value")

        actual_val = None
        lead_data = execution.context_data.get("lead", {})
        if field in lead_data:
            actual_val = lead_data[field]
        elif execution.lead_id:
            lead = session.get(Lead, execution.lead_id)
            if lead:
                actual_val = getattr(lead, field, None)

        is_met = _evaluate_comparator(actual_val, comparator, target_value)
        out_msg = f"Condition evaluated to {is_met} (actual: {actual_val}, target: {target_value})"
        _record_step(session, execution, node.id, node_type, "success", config, {"condition_result": is_met, "detail": out_msg})

        execution.current_node_id = node.next_node_id if is_met else (node.alternate_node_id or None)

    # 4. APPROVAL GATE: human supervisor check
    elif node_type == "approval_gate":
        action_name = config.get("action_summary", "Review required action")
        gate = WorkflowApprovalGate(
            organization_id=organization.id,
            execution_id=execution.id,
            node_id=node.id,
            action_type=node.action_type or "manual_review",
            summary=action_name,
            proposed_payload=config,
            status="pending",
        )
        session.add(gate)
        execution.status = "waiting_approval"
        _record_step(session, execution, node.id, node_type, "waiting", config, {"gate_id": gate.id})
        return

    # 5. ACTION node: perform business mutation
    elif node_type == "action":
        action_type = node.action_type or config.get("action_type")
        action_result = _execute_action(session, organization, execution, action_type, config)
        _record_step(session, execution, node.id, node_type, "success", config, action_result)
        execution.current_node_id = node.next_node_id

    else:
        execution.current_node_id = node.next_node_id

    # Check termination
    if not execution.current_node_id:
        execution.status = "completed"
        execution.completed_at = now()
        execution.workflow.completed_count += 1


def _execute_action(
    session: Session,
    organization: Organization,
    execution: WorkflowExecution,
    action_type: str | None,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Execute specific CRM, assignment, or communication mutations with safety guards."""
    lead = session.get(Lead, execution.lead_id) if execution.lead_id else None

    if action_type == "create_task" and lead:
        task = CrmTask(
            organization_id=organization.id,
            lead_id=lead.id,
            title=config.get("title", f"Follow up with {lead.company_name}"),
            status="open",
            due_at=now() + timedelta(days=int(config.get("due_in_days", 1))),
        )
        session.add(task)
        session.flush()
        return {"action": "create_task", "task_id": task.id}

    elif action_type == "update_lifecycle_stage" and lead:
        new_stage = config.get("lifecycle_stage", "mql")
        lead.lifecycle_stage = new_stage
        return {"action": "update_lifecycle_stage", "new_stage": new_stage}

    elif action_type == "assign_lead" and lead:
        assignee_id = config.get("assignee_id")
        lead.owner_id = assignee_id
        return {"action": "assign_lead", "assignee_id": assignee_id}

    elif action_type == "add_score" and lead:
        inc = int(config.get("score_points", 10))
        lead.score = (lead.score or 0) + inc
        return {"action": "add_score", "new_score": lead.score}

    elif action_type in ("send_email", "send_whatsapp", "send_sms"):
        channel = action_type.replace("send_", "")
        recipient = lead.email if (channel == "email" and lead) else (lead.phone if lead else None)
        
        # Verify opt-out consent
        if recipient:
            consent = session.scalar(
                select(ChannelConsent).where(
                    ChannelConsent.organization_id == organization.id,
                    ChannelConsent.channel == channel,
                    ChannelConsent.address == recipient,
                )
            )
            if consent and consent.status == "opted_out":
                return {"action": action_type, "status": "skipped", "reason": "Recipient opted out"}

        return {
            "action": action_type,
            "status": "queued",
            "channel": channel,
            "recipient": recipient,
            "template": config.get("template_name", "standard"),
        }

    elif action_type == "http_request":
        return _execute_http_request(config)

    return {"action": action_type or "noop", "status": "executed"}


_ALLOWED_HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_MAX_HTTP_TIMEOUT = 60.0


def _execute_http_request(config: dict[str, Any]) -> dict[str, Any]:
    """Outbound HTTP webhook action with SSRF guard and strict limits.

    Only explicitly configured headers are sent (no ambient credential
    forwarding), redirects are not followed, and the URL must pass
    ``validate_safe_url`` (scheme allowlist + DNS-resolution checks).
    """
    import httpx

    from app import security_utils

    url = (config.get("url") or "").strip()
    method = (config.get("method") or "POST").upper()
    if method not in _ALLOWED_HTTP_METHODS:
        return {"action": "http_request", "status": "failed",
                "error": f"HTTP method '{method}' is not allowed."}
    try:
        safe_url = security_utils.validate_safe_url(url)
    except Exception as exc:
        detail = getattr(exc, "detail", str(exc))
        return {"action": "http_request", "status": "failed", "error": f"URL rejected: {detail}"}

    headers = config.get("headers") or {}
    if not isinstance(headers, dict):
        headers = {}
    headers = {str(k): str(v) for k, v in headers.items()}

    body = config.get("body")
    json_body = body if isinstance(body, dict) else None
    text_body = body if isinstance(body, str) else None
    try:
        timeout = min(max(float(config.get("timeout_seconds") or 15), 1.0), _MAX_HTTP_TIMEOUT)
    except (TypeError, ValueError):
        timeout = 15.0

    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            resp = client.request(method, safe_url, headers=headers, json=json_body, content=text_body)
    except httpx.HTTPError as exc:
        return {"action": "http_request", "status": "failed", "error": f"Request failed: {exc}"}

    return {
        "action": "http_request",
        "status": "completed" if resp.status_code < 400 else "failed",
        "http_status": resp.status_code,
        "response_snippet": resp.text[:500],
    }


def _evaluate_comparator(actual: Any, comparator: str, target: Any) -> bool:
    if actual is None:
        return False
    try:
        if comparator in ("gte", ">="):
            return float(actual) >= float(target)
        elif comparator in ("gt", ">"):
            return float(actual) > float(target)
        elif comparator in ("lte", "<="):
            return float(actual) <= float(target)
        elif comparator in ("lt", "<"):
            return float(actual) < float(target)
        elif comparator in ("eq", "=="):
            return str(actual).lower() == str(target).lower()
        elif comparator in ("neq", "!="):
            return str(actual).lower() != str(target).lower()
        elif comparator == "contains":
            return str(target).lower() in str(actual).lower()
    except (ValueError, TypeError):
        return False
    return False


def _record_step(
    session: Session,
    execution: WorkflowExecution,
    node_id: str,
    node_type: str,
    status: str,
    input_data: dict,
    output_data: dict,
) -> None:
    step = WorkflowExecutionStep(
        execution_id=execution.id,
        node_id=node_id,
        node_type=node_type,
        status=status,
        input_data=input_data,
        output_data=output_data,
        executed_at=now(),
    )
    session.add(step)


# ---------------------------------------------------------------------------
# Event Dispatcher
# ---------------------------------------------------------------------------

def dispatch_automation_event(
    session: Session,
    organization: Organization,
    event_type: str,
    payload: dict[str, Any],
) -> list[WorkflowExecution]:
    """Inspect active workflows for matching trigger event and enroll target entity."""
    workflows = session.scalars(
        select(AutomationWorkflow).where(
            AutomationWorkflow.organization_id == organization.id,
            AutomationWorkflow.is_active.is_(True),
            AutomationWorkflow.trigger_type == event_type,
        )
    ).all()

    executions = []
    lead_id = payload.get("lead_id")
    lead = session.scalar(select(Lead).where(
        Lead.id == lead_id, Lead.organization_id == organization.id,
    )) if lead_id else None
    if lead_id and lead is None:
        raise LookupError("Lead not found.")

    for wf in workflows:
        cfg = wf.trigger_config or {}
        # Filter matching
        if event_type == "form_submitted":
            if cfg.get("form_id") and cfg["form_id"] != payload.get("form_id"):
                continue
        elif event_type == "stage_changed":
            if cfg.get("target_stage") and cfg["target_stage"] != payload.get("new_stage"):
                continue

        ex = start_execution(session, organization, wf, lead=lead, context=payload)
        executions.append(ex)

    return executions


# ---------------------------------------------------------------------------
# Approval Gates
# ---------------------------------------------------------------------------

def list_approval_gates(session: Session, organization: Organization, pending_only: bool = True) -> list[WorkflowApprovalGate]:
    query = select(WorkflowApprovalGate).where(WorkflowApprovalGate.organization_id == organization.id)
    if pending_only:
        query = query.where(WorkflowApprovalGate.status == "pending")
    return list(session.scalars(query.order_by(WorkflowApprovalGate.created_at.desc())).all())


def resolve_approval_gate(
    session: Session,
    organization: Organization,
    user: User,
    gate_id: str,
    decision: str,  # approve | reject
    note: str | None = None,
) -> WorkflowApprovalGate:
    gate = session.scalar(
        select(WorkflowApprovalGate).where(
            WorkflowApprovalGate.organization_id == organization.id,
            WorkflowApprovalGate.id == gate_id,
        ).with_for_update()
    )
    if not gate:
        raise LookupError("Approval gate not found.")

    if gate.status != "pending":
        return gate
    if decision not in ("approve", "reject"):
        raise ValueError("Invalid approval decision")
    gate.status = "approved" if decision == "approve" else "rejected"
    gate.resolved_by = user.id
    gate.decision_note = note.strip() if note else None
    gate.resolved_at = now()

    execution = gate.execution
    if execution:
        if decision == "approve":
            node = session.get(WorkflowNode, gate.node_id)
            if (not checkpoint_matches(execution) or execution.organization_id != organization.id or not node
                    or node.workflow_id != execution.workflow_id
                    or execution.current_node_id != node.id or execution.status != "waiting_approval"):
                raise LookupError("Approval checkpoint no longer valid.")
            execution.status = "running"
            execution.current_node_id = node.next_node_id
            if execution.context_data.get("event_id") or not execution.current_node_id:
                advance_local_execution(session, organization, execution)
            # Resume execution
            step_count = 0
            while execution.status == "running" and execution.current_node_id and step_count < 30:
                step_count += 1
                _execute_node(session, organization, execution)
        else:
            execution.status = "cancelled"
            execution.completed_at = now()

    session.commit()
    session.refresh(gate)
    return gate


# ---------------------------------------------------------------------------
# Audience Segments
# ---------------------------------------------------------------------------

def list_segments(session: Session, organization: Organization) -> list[AudienceSegment]:
    return list(
        session.scalars(
            select(AudienceSegment)
            .where(AudienceSegment.organization_id == organization.id)
            .order_by(AudienceSegment.created_at.desc())
        ).all()
    )


def create_segment(
    session: Session,
    organization: Organization,
    name: str,
    rules: dict[str, Any],
    description: str | None = None,
) -> AudienceSegment:
    segment = AudienceSegment(
        organization_id=organization.id,
        name=name.strip(),
        description=description.strip() if description else None,
        rules=rules,
    )
    session.add(segment)
    session.flush()

    # Calculate initial lead count
    count = count_segment_leads(session, organization, rules)
    segment.lead_count_cached = count
    session.commit()
    session.refresh(segment)
    return segment


def count_segment_leads(session: Session, organization: Organization, rules: dict[str, Any]) -> int:
    conditions = [Lead.organization_id == organization.id, Lead.merged_into_id.is_(None)]
    if "lifecycle_stage" in rules and rules["lifecycle_stage"]:
        conditions.append(Lead.lifecycle_stage == rules["lifecycle_stage"])
    if "min_score" in rules and rules["min_score"] is not None:
        conditions.append(Lead.score >= int(rules["min_score"]))
    if "industry" in rules and rules["industry"]:
        conditions.append(func.lower(Lead.industry) == rules["industry"].lower())
    if "source" in rules and rules["source"]:
        conditions.append(Lead.source == rules["source"])

    return session.scalar(select(func.count(Lead.id)).where(*conditions)) or 0


def enroll_customer_event(session: Session, event) -> None:
    """Consume a verified event in the caller's transaction. No external I/O."""
    if not event.lead_id:
        return
    org = session.get(Organization, event.organization_id)
    if not org or org.status not in ("active", "trial"):
        raise LookupError("Inactive event workspace")
    lead = session.scalar(select(Lead).where(
        Lead.id == event.lead_id, Lead.organization_id == org.id,
    ).with_for_update())
    if not lead:
        raise LookupError("Missing event lead")
    workflows = session.scalars(select(AutomationWorkflow).where(
        AutomationWorkflow.organization_id == org.id,
        AutomationWorkflow.is_active.is_(True),
        AutomationWorkflow.trigger_type.in_((event.event_name, "event_ingested")),
    ).order_by(AutomationWorkflow.id).with_for_update())
    for wf in workflows:
        cfg = wf.trigger_config or {}
        if cfg.get("customer_events_enabled") is not True:
            continue
        if cfg.get("form_id") and cfg["form_id"] != event.properties.get("form_id"):
            continue
        if cfg.get("target_stage") and cfg["target_stage"] != event.properties.get("new_stage"):
            continue
        execution = WorkflowExecution(
            organization_id=org.id, workflow_id=wf.id, lead_id=lead.id,
            current_node_id=wf.entry_node_id, status="running",
            context_data={"event_id": event.id, "event_name": event.event_name,
                          "_graph_version": graph_version(wf),
                          "lead": {"id": lead.id, "score": lead.score,
                                   "lifecycle_stage": lead.lifecycle_stage}},
        )
        session.add(execution)
        wf.enrolled_count += 1
        session.flush()
        advance_local_execution(session, org, execution)


def advance_local_execution(session, organization, execution):
    """Keep automatic event processing limited to transactional operations."""
    for _ in range(30):
        if execution.status != "running":
            return
        if not execution.current_node_id:
            execution.status = "completed"
            execution.completed_at = now()
            execution.workflow.completed_count += 1
            return
        node = session.get(WorkflowNode, execution.current_node_id)
        if not node or node.workflow_id != execution.workflow_id:
            raise LookupError("Missing workflow node")
        action = node.action_type or (node.config or {}).get("action_type")
        if node.node_type == "action" and action not in {
            "create_task", "add_score", "update_lifecycle_stage",
        }:
            execution.status = "paused"
            execution.error_message = "Action requires separate authorization and delivery."
            return
        if node.node_type not in {"trigger", "condition", "delay", "approval_gate", "action"}:
            raise ValueError("Unsupported workflow node")
        _execute_node(session, organization, execution)
    if execution.status == "running":
        execution.status = "paused"
        execution.error_message = "Workflow step limit reached."


def resume_due_execution(session: Session, execution_id: str) -> bool:
    """Lock the persisted delay checkpoint and commit its local effects together."""
    from app.tenancy import bind_tenant

    execution = session.scalar(select(WorkflowExecution).where(
        WorkflowExecution.id == execution_id,
        WorkflowExecution.status == "waiting_delay",
        WorkflowExecution.next_step_at <= now(),
    ).with_for_update(skip_locked=True))
    if not execution:
        return False
    bind_tenant(session, execution.organization_id)
    org = session.get(Organization, execution.organization_id)
    workflow = execution.workflow
    node = session.get(WorkflowNode, execution.current_node_id)
    if (not org or org.status not in ("active", "trial") or not workflow or not workflow.is_active
            or workflow.organization_id != org.id or not node or node.workflow_id != workflow.id
            or node.node_type != "delay" or not checkpoint_matches(execution)):
        execution.status = "paused"
        execution.error_message = "Workspace, workflow or delay checkpoint changed."
        return False
    if execution.lead_id and not session.scalar(select(Lead.id).where(
        Lead.id == execution.lead_id, Lead.organization_id == org.id,
    ).with_for_update()):
        execution.status = "paused"
        execution.error_message = "Lead unavailable."
        return False
    execution.current_node_id = node.next_node_id
    execution.next_step_at = None
    execution.status = "running"
    advance_local_execution(session, org, execution)
    return True


def graph_version(workflow: AutomationWorkflow) -> str:
    """Pin executable node settings so a delayed job cannot silently run an edited graph."""
    import hashlib
    import json

    graph = [(node.id, node.node_type, node.action_type, node.config,
              node.next_node_id, node.alternate_node_id) for node in workflow.nodes]
    canonical = json.dumps(sorted(graph), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def checkpoint_matches(execution: WorkflowExecution) -> bool:
    version = execution.context_data.get("_graph_version")
    return not version or version == graph_version(execution.workflow)
