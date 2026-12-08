from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.projects.models import Project, ProjectMilestone, ProjectTask
from app.projects.schemas import ProjectCreate, MilestoneCreate, ProjectTaskCreate
from app.crm.models import Opportunity


def list_projects(db: Session, org_id: str) -> list[Project]:
    return list(db.scalars(
        select(Project)
        .where(Project.organization_id == org_id)
        .order_by(Project.created_at.desc())
    ).all())


def create_project(db: Session, org_id: str, data: ProjectCreate, user_id: str | None = None) -> Project:
    project = Project(
        organization_id=org_id,
        deal_id=data.deal_id,
        lead_id=data.lead_id,
        name=data.name.strip(),
        description=data.description,
        client_name=data.client_name.strip(),
        client_email=data.client_email,
        status="active",
        budget=data.budget,
        currency=data.currency,
        start_date=data.start_date,
        target_end_date=data.target_end_date,
        owner_id=user_id,
    )
    if data.initial_milestones:
        for idx, ms in enumerate(data.initial_milestones):
            project.milestones.append(
                ProjectMilestone(
                    title=ms.title,
                    description=ms.description,
                    due_date=ms.due_date,
                    sequence_order=ms.sequence_order if ms.sequence_order else idx + 1,
                    status="pending" if idx > 0 else "in_progress",
                )
            )
    if data.initial_tasks:
        for t in data.initial_tasks:
            project.tasks.append(
                ProjectTask(
                    title=t.title,
                    description=t.description,
                    priority=t.priority or "medium",
                    due_date=t.due_date,
                    status="todo",
                )
            )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def create_project_from_deal(db: Session, org_id: str, deal_id: str, user_id: str | None = None) -> Project:
    deal = db.scalar(
        select(Opportunity).where(Opportunity.id == deal_id, Opportunity.organization_id == org_id)
    )
    if not deal:
        raise HTTPException(status_code=404, detail="Opportunity not found.")

    project = Project(
        organization_id=org_id,
        deal_id=deal.id,
        lead_id=deal.lead_id,
        name=f"Delivery: {deal.name}",
        description=f"Auto-generated client delivery project from Won Opportunity {deal.name}",
        client_name=deal.name.split(" - ")[0] if " - " in deal.name else deal.name,
        status="active",
        budget=deal.amount,
        currency=deal.currency,
        owner_id=user_id,
    )
    # Default milestones
    m1 = ProjectMilestone(title="Kickoff & Discovery", status="achieved", sequence_order=1)
    m2 = ProjectMilestone(title="Implementation & Setup", status="in_progress", sequence_order=2)
    m3 = ProjectMilestone(title="Client Review & Signoff", status="pending", sequence_order=3)
    project.milestones.extend([m1, m2, m3])

    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def add_milestone(db: Session, org_id: str, project_id: str, data: MilestoneCreate) -> ProjectMilestone:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.organization_id == org_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    milestone = ProjectMilestone(
        project_id=project.id,
        title=data.title,
        description=data.description,
        due_date=data.due_date,
        sequence_order=data.sequence_order,
        status="pending",
    )
    db.add(milestone)
    db.commit()
    db.refresh(milestone)
    return milestone


def add_task(db: Session, org_id: str, project_id: str, data: ProjectTaskCreate) -> ProjectTask:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.organization_id == org_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    task = ProjectTask(
        project_id=project.id,
        milestone_id=data.milestone_id,
        title=data.title,
        description=data.description,
        priority=data.priority,
        due_date=data.due_date,
        status="todo",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def toggle_task(db: Session, org_id: str, task_id: str) -> ProjectTask:
    task = db.scalar(
        select(ProjectTask)
        .join(Project, ProjectTask.project_id == Project.id)
        .where(ProjectTask.id == task_id, Project.organization_id == org_id)
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    task.status = "done" if task.status != "done" else "todo"
    db.commit()
    db.refresh(task)
    return task


def update_task_fields(
    db: Session,
    org_id: str,
    task_id: str,
    new_status: str | None = None,
    new_priority: str | None = None,
) -> ProjectTask:
    task = db.scalar(
        select(ProjectTask)
        .join(Project, ProjectTask.project_id == Project.id)
        .where(ProjectTask.id == task_id, Project.organization_id == org_id)
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    if new_status:
        task.status = new_status
    if new_priority:
        task.priority = new_priority

    db.commit()
    db.refresh(task)
    return task


def update_project_status(db: Session, org_id: str, project_id: str, new_status: str) -> Project:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.organization_id == org_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    project.status = new_status
    if new_status == "completed":
        project.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(project)
    return project
