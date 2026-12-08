from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.database import get_db
from app.projects.schemas import (
    ProjectCreate,
    ProjectResponse,
    MilestoneCreate,
    MilestoneResponse,
    ProjectTaskCreate,
    ProjectTaskResponse,
)
from app.projects import service

router = APIRouter(prefix="/projects", tags=["Project Delivery & Operations"])


@router.get("", response_model=list[ProjectResponse])
def get_projects(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.list_projects(db, tenant.organization_id)


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    data: ProjectCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.create_project(db, tenant.organization_id, data, tenant.user_id)


@router.post("/from-deal/{deal_id}", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project_from_deal(
    deal_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.create_project_from_deal(db, tenant.organization_id, deal_id, tenant.user_id)


@router.post("/{project_id}/milestones", response_model=MilestoneResponse, status_code=status.HTTP_201_CREATED)
def add_milestone(
    project_id: str,
    data: MilestoneCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.add_milestone(db, tenant.organization_id, project_id, data)


@router.post("/{project_id}/tasks", response_model=ProjectTaskResponse, status_code=status.HTTP_201_CREATED)
def add_task(
    project_id: str,
    data: ProjectTaskCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.add_task(db, tenant.organization_id, project_id, data)


@router.post("/tasks/{task_id}/toggle", response_model=ProjectTaskResponse)
def toggle_task(
    task_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.toggle_task(db, tenant.organization_id, task_id)


@router.post("/{project_id}/status", response_model=ProjectResponse)
def update_project_status(
    project_id: str,
    new_status: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.update_project_status(db, tenant.organization_id, project_id, new_status)


# --- ClickUp-Grade Collaboration & Task Chat ---
from pydantic import BaseModel
from sqlalchemy import select
from app.studio.models import DeliveryTaskComment, now


class TaskCommentCreate(BaseModel):
    content: str
    attachments: list = []


class TaskStatusUpdate(BaseModel):
    status: str | None = None
    priority: str | None = None


@router.post("/tasks/{task_id}/status", response_model=ProjectTaskResponse)
def update_task_status_endpoint(
    task_id: str,
    data: TaskStatusUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Updates a delivery task status or priority."""
    return service.update_task_fields(db, tenant.organization_id, task_id, data.status, data.priority)


@router.get("/tasks/{task_id}/comments")
def get_task_comments(
    task_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Retrieves real-time collaboration thread and chat for a task."""
    comments = db.scalars(
        select(DeliveryTaskComment)
        .where(DeliveryTaskComment.task_id == task_id)
        .order_by(DeliveryTaskComment.created_at.asc())
    ).all()
    return [
        {
            "id": c.id,
            "task_id": c.task_id,
            "author_id": c.author_id,
            "author_name": c.author_name,
            "content": c.content,
            "attachments": c.attachments,
            "created_at": c.created_at,
        }
        for c in comments
    ]


@router.post("/tasks/{task_id}/comments", status_code=status.HTTP_201_CREATED)
def add_task_comment(
    task_id: str,
    data: TaskCommentCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Adds a contextual message or chat response to a project delivery task."""
    author_name = tenant.user.full_name if (tenant.user and hasattr(tenant.user, "full_name")) else "Project Member"
    comment = DeliveryTaskComment(
        task_id=task_id,
        author_id=tenant.user_id,
        author_name=author_name,
        content=data.content,
        attachments=data.attachments,
    )
    db.add(comment)
    db.commit()
    return {
        "id": comment.id,
        "task_id": comment.task_id,
        "author_name": comment.author_name,
        "content": comment.content,
        "created_at": comment.created_at,
    }


@router.get("/{project_id}/finance-summary")
def get_project_finance_summary(
    project_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Returns standalone project delivery completion, milestone progress, and budget summary."""
    from app.projects.models import Project, ProjectMilestone, ProjectTask

    project = db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.organization_id == tenant.organization_id,
        )
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    milestones = db.scalars(
        select(ProjectMilestone).where(ProjectMilestone.project_id == project.id)
    ).all()
    tasks = db.scalars(
        select(ProjectTask).where(ProjectTask.project_id == project.id)
    ).all()

    total_milestones = len(milestones)
    achieved_milestones = sum(1 for m in milestones if m.status == "achieved")
    milestone_completion_pct = (
        round((achieved_milestones / total_milestones) * 100.0, 2) if total_milestones else 0.0
    )

    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.status in ("done", "completed"))
    task_completion_pct = (
        round((completed_tasks / total_tasks) * 100.0, 2) if total_tasks else 0.0
    )

    return {
        "project_id": project.id,
        "name": project.name,
        "status": project.status,
        "standalone": project.deal_id is None and project.lead_id is None,
        "deal_id": project.deal_id,
        "lead_id": project.lead_id,
        "budget": float(project.budget or 0.0),
        "currency": project.currency,
        "milestones": {
            "total": total_milestones,
            "achieved": achieved_milestones,
            "completion_pct": milestone_completion_pct,
        },
        "tasks": {
            "total": total_tasks,
            "completed": completed_tasks,
            "completion_pct": task_completion_pct,
        },
        "deliverable_status": (
            "ready_to_close"
            if total_tasks > 0 and completed_tasks == total_tasks
            else "in_delivery"
        ),
    }
