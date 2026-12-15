"""Configured AI agents: CRUD, guarded execution, human approvals and action logs."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.actions import ACTIONS
from app.agents.models import (
    AIAgentDefinition,
    AITokenBudget,
    AgentActionLog,
    AgentApproval,
    AgentRunLog,
    now,
)


class AgentError(ValueError):
    """Invalid agent configuration or request."""


class AgentPermissionError(PermissionError):
    """The caller or agent is not allowed to run the requested action."""


class AgentBudgetError(AgentError):
    """The workspace monthly token budget would be exceeded."""


def serialize_definition(definition: AIAgentDefinition) -> dict:
    return {
        "id": definition.id,
        "name": definition.name,
        "slug": definition.slug,
        "agent_type": definition.agent_type,
        "description": definition.description,
        "system_prompt": definition.system_prompt,
        "tools": definition.tools or [],
        "provider": definition.provider,
        "requires_approval": definition.requires_approval,
        "max_steps": definition.max_steps,
        "is_active": definition.is_active,
        "created_by_id": definition.created_by_id,
        "created_at": definition.created_at,
        "updated_at": definition.updated_at,
    }


def serialize_action_log(log: AgentActionLog) -> dict:
    return {
        "id": log.id,
        "agent_definition_id": log.agent_definition_id,
        "run_log_id": log.run_log_id,
        "action_type": log.action_type,
        "target_entity_type": log.target_entity_type,
        "target_entity_id": log.target_entity_id,
        "status": log.status,
        "request": log.request or {},
        "result": log.result or {},
        "error": log.error,
        "created_at": log.created_at,
    }


def serialize_approval(approval: AgentApproval) -> dict:
    return {
        "id": approval.id,
        "agent_definition_id": approval.agent_definition_id,
        "run_log_id": approval.run_log_id,
        "action_type": approval.action_type,
        "payload": approval.payload or {},
        "status": approval.status,
        "requested_by_id": approval.requested_by_id,
        "decided_by_id": approval.decided_by_id,
        "decision_note": approval.decision_note,
        "created_at": approval.created_at,
        "decided_at": approval.decided_at,
    }


def _validate_tools(tools: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    for tool in tools or []:
        key = str(tool).strip()
        if not key:
            continue
        if key not in ACTIONS:
            raise AgentError(f"Unknown agent action '{key}'.")
        if key not in cleaned:
            cleaned.append(key)
    return cleaned


def list_definitions(session: Session, org_id: str) -> list[AIAgentDefinition]:
    return list(
        session.scalars(
            select(AIAgentDefinition)
            .where(AIAgentDefinition.organization_id == org_id)
            .order_by(AIAgentDefinition.name)
        ).all()
    )


def get_definition(session: Session, org_id: str, definition_id: str) -> AIAgentDefinition:
    definition = session.get(AIAgentDefinition, definition_id)
    if not definition or definition.organization_id != org_id:
        raise LookupError("Agent definition not found.")
    return definition


def create_definition(
    session: Session, org_id: str, actor_id: str | None, values: dict
) -> AIAgentDefinition:
    existing = session.scalar(
        select(AIAgentDefinition).where(
            AIAgentDefinition.organization_id == org_id,
            AIAgentDefinition.slug == values["slug"],
        )
    )
    if existing:
        raise AgentError("An agent with this slug already exists.")
    definition = AIAgentDefinition(
        organization_id=org_id,
        name=values["name"].strip(),
        slug=values["slug"].strip().lower(),
        agent_type=(values.get("agent_type") or "custom").strip()[:50],
        description=values.get("description"),
        system_prompt=values.get("system_prompt"),
        tools=_validate_tools(values.get("tools")),
        provider=(values.get("provider") or "auto").strip()[:30],
        requires_approval=bool(values.get("requires_approval", False)),
        max_steps=int(values.get("max_steps") or 3),
        is_active=bool(values.get("is_active", True)),
        created_by_id=actor_id,
    )
    session.add(definition)
    session.flush()
    return definition


def update_definition(
    session: Session, definition: AIAgentDefinition, values: dict
) -> AIAgentDefinition:
    if "tools" in values and values["tools"] is not None:
        definition.tools = _validate_tools(values["tools"])
    for field in (
        "name",
        "agent_type",
        "description",
        "system_prompt",
        "provider",
        "requires_approval",
        "max_steps",
        "is_active",
    ):
        if field in values and values[field] is not None:
            setattr(definition, field, values[field])
    definition.updated_at = now()
    session.flush()
    return definition


def delete_definition(session: Session, definition: AIAgentDefinition) -> None:
    session.delete(definition)
    session.flush()


def _role_rank() -> dict[str, int]:
    from app.auth.dependencies import ROLE_HIERARCHY

    return ROLE_HIERARCHY


def _check_budget(session: Session, org_id: str, estimated_tokens: int) -> AITokenBudget:
    budget = session.scalar(
        select(AITokenBudget).where(AITokenBudget.organization_id == org_id)
    )
    if not budget:
        budget = AITokenBudget(
            organization_id=org_id,
            monthly_token_limit=500000,
            tokens_used_this_month=0,
        )
        session.add(budget)
        session.flush()
    if budget.tokens_used_this_month + estimated_tokens > budget.monthly_token_limit:
        raise AgentBudgetError("Monthly AI token budget exceeded for this organization.")
    return budget


def run_configured_agent(
    session: Session,
    org_id: str,
    actor_id: str | None,
    actor_role: str,
    definition: AIAgentDefinition,
    payload: dict,
) -> dict:
    """Run a configured agent with explicit, allowlisted actions."""
    if not definition.is_active:
        raise AgentError("This agent is not active.")
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise AgentError("prompt is required.")

    steps = [dict(step) for step in (payload.get("actions") or [])]
    if payload.get("action"):
        steps.insert(
            0,
            {"action": payload["action"], "parameters": payload.get("parameters") or {}},
        )
    if len(steps) > int(definition.max_steps or 3):
        raise AgentError(
            f"This agent allows at most {definition.max_steps} action(s) per run."
        )

    enabled_tools = list(definition.tools or [])
    target_lead_id = payload.get("target_lead_id")
    estimated_tokens = max(
        120, min(1500, len(prompt.split()) * 25 + len(steps) * 80)
    )
    budget = _check_budget(session, org_id, estimated_tokens)
    ranks = _role_rank()

    run_log = AgentRunLog(
        organization_id=org_id,
        agent_type=definition.agent_type or definition.slug,
        target_entity_type="lead" if target_lead_id else "workspace",
        target_entity_id=target_lead_id,
        status="running",
        input_context={
            "prompt": prompt,
            "definition_id": definition.id,
            "definition_slug": definition.slug,
            "provider": definition.provider,
            "caller_role": actor_role,
            "steps": [step.get("action") for step in steps],
        },
        output_summary="",
        recommendations=[],
        confidence_score=0.9,
        tokens_used=estimated_tokens,
    )
    session.add(run_log)
    session.flush()

    results: list[dict] = []
    approvals: list[dict] = []
    completed = failed = 0

    for step in steps:
        key = str(step.get("action") or "").strip()
        spec = ACTIONS.get(key)
        if spec is None:
            failed += 1
            results.append({"action": key, "status": "failed", "error": "Unknown action."})
            session.add(
                AgentActionLog(
                    organization_id=org_id,
                    agent_definition_id=definition.id,
                    run_log_id=run_log.id,
                    action_type=key or "unknown",
                    status="failed",
                    request=step.get("parameters") or {},
                    result={},
                    error="Unknown action.",
                )
            )
            continue
        if key not in enabled_tools:
            raise AgentPermissionError(
                f"Action '{key}' is not enabled on agent '{definition.name}'."
            )
        if ranks.get(actor_role, 0) < ranks.get(spec["min_role"], 0):
            raise AgentPermissionError(
                f"Action '{key}' requires at least '{spec['min_role']}' role."
            )
        params = step.get("parameters") or {}
        if not isinstance(params, dict):
            raise AgentError("Action parameters must be an object.")
        params = dict(params)
        if target_lead_id and not params.get("lead_id") and spec.get("target_entity_type") == "lead":
            params["lead_id"] = target_lead_id
        target_id = str(params.get("lead_id") or target_lead_id or "") or None

        if definition.requires_approval:
            approval = AgentApproval(
                organization_id=org_id,
                agent_definition_id=definition.id,
                run_log_id=run_log.id,
                action_type=key,
                payload={"parameters": params, "target_lead_id": target_lead_id},
                status="pending",
                requested_by_id=actor_id,
            )
            session.add(approval)
            session.flush()
            session.add(
                AgentActionLog(
                    organization_id=org_id,
                    agent_definition_id=definition.id,
                    run_log_id=run_log.id,
                    action_type=key,
                    target_entity_type=spec["target_entity_type"],
                    target_entity_id=target_id,
                    status="pending_approval",
                    request=params,
                    result={"approval_id": approval.id},
                )
            )
            session.flush()
            approvals.append(serialize_approval(approval))
            results.append(
                {"action": key, "status": "pending_approval", "approval_id": approval.id}
            )
            continue

        status = "completed"
        error: str | None = None
        try:
            result = spec["handler"](session, org_id, actor_id, params)
        except ValueError as exc:
            status = "failed"
            error = str(exc)
            result = {"error": error}
        except Exception as exc:  # keep the run audit trail even on unexpected errors
            status = "failed"
            error = str(exc)[:500]
            result = {"error": error}
        if status == "completed":
            completed += 1
        else:
            failed += 1
        session.add(
            AgentActionLog(
                organization_id=org_id,
                agent_definition_id=definition.id,
                run_log_id=run_log.id,
                action_type=key,
                target_entity_type=spec["target_entity_type"],
                target_entity_id=target_id,
                status=status,
                request=params,
                result=result,
                error=error,
            )
        )
        session.flush()
        results.append({"action": key, "status": status, "result": result})

    if approvals and completed == 0 and failed == 0:
        run_log.status = "pending_approval"
    elif failed:
        run_log.status = "completed_with_errors"
    else:
        run_log.status = "completed"
    run_log.output_summary = (
        f"[{definition.name}] {completed} action(s) completed, "
        f"{len(approvals)} awaiting approval, {failed} failed. "
        f"Request: {prompt[:200]}"
    )
    run_log.recommendations = [
        f"Completed {r['action']}" if r.get("status") == "completed"
        else f"Approve or reject {r['action']}"
        if r.get("status") == "pending_approval"
        else f"Fix failed action {r['action']}"
        for r in results
    ]
    budget.tokens_used_this_month += estimated_tokens
    session.flush()
    return {
        "run_id": run_log.id,
        "status": run_log.status,
        "summary": run_log.output_summary,
        "tokens_used": estimated_tokens,
        "results": results,
        "approvals": approvals,
    }


def list_action_logs(
    session: Session,
    org_id: str,
    *,
    agent_definition_id: str | None = None,
    run_log_id: str | None = None,
    log_status: str | None = None,
    limit: int = 100,
) -> list[AgentActionLog]:
    statement = select(AgentActionLog).where(AgentActionLog.organization_id == org_id)
    if agent_definition_id:
        statement = statement.where(AgentActionLog.agent_definition_id == agent_definition_id)
    if run_log_id:
        statement = statement.where(AgentActionLog.run_log_id == run_log_id)
    if log_status:
        statement = statement.where(AgentActionLog.status == log_status)
    return list(
        session.scalars(
            statement.order_by(AgentActionLog.created_at.desc()).limit(limit)
        ).all()
    )


def list_approvals(
    session: Session, org_id: str, *, approval_status: str | None = None
) -> list[AgentApproval]:
    statement = select(AgentApproval).where(AgentApproval.organization_id == org_id)
    if approval_status:
        statement = statement.where(AgentApproval.status == approval_status)
    return list(
        session.scalars(statement.order_by(AgentApproval.created_at.desc())).all()
    )


def decide_approval(
    session: Session,
    org_id: str,
    actor_id: str | None,
    actor_role: str,
    approval_id: str,
    *,
    approve: bool,
    note: str | None = None,
) -> dict:
    approval = session.get(AgentApproval, approval_id)
    if not approval or approval.organization_id != org_id:
        raise LookupError("Approval request not found.")
    if approval.status != "pending":
        raise AgentError("This approval request was already decided.")
    approval.decided_by_id = actor_id
    approval.decided_at = now()
    approval.decision_note = note
    if not approve:
        approval.status = "rejected"
        session.flush()
        return {"approval": serialize_approval(approval), "result": None}

    spec = ACTIONS.get(approval.action_type)
    if spec is None:
        raise AgentError("The requested action no longer exists.")
    ranks = _role_rank()
    if ranks.get(actor_role, 0) < ranks.get(spec["min_role"], 0):
        raise AgentPermissionError(
            f"Action '{approval.action_type}' requires at least '{spec['min_role']}' role."
        )
    payload = approval.payload or {}
    params = dict(payload.get("parameters") or {})
    if payload.get("target_lead_id") and not params.get("lead_id") and spec.get("target_entity_type") == "lead":
        params["lead_id"] = payload["target_lead_id"]
    try:
        result = spec["handler"](session, org_id, actor_id, params)
    except ValueError as exc:
        raise AgentError(str(exc)) from exc
    approval.status = "approved"
    log = AgentActionLog(
        organization_id=org_id,
        agent_definition_id=approval.agent_definition_id,
        run_log_id=approval.run_log_id,
        action_type=approval.action_type,
        target_entity_type=spec["target_entity_type"],
        target_entity_id=str(params.get("lead_id") or payload.get("target_lead_id") or "") or None,
        status="completed",
        request=params,
        result=result,
    )
    session.add(log)
    session.flush()
    return {
        "approval": serialize_approval(approval),
        "result": result,
        "action_log_id": log.id,
    }
