from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field


class MilestoneCreate(BaseModel):
    title: str = Field(..., max_length=200)
    description: str | None = None
    due_date: date | None = None
    sequence_order: int = 0


class ProjectTaskCreate(BaseModel):
    title: str = Field(..., max_length=200)
    description: str | None = None
    milestone_id: str | None = None
    priority: str = "medium"
    due_date: date | None = None


class ProjectCreate(BaseModel):
    name: str = Field(..., max_length=200)
    description: str | None = None
    client_name: str
    client_email: str | None = None
    deal_id: str | None = None
    lead_id: str | None = None
    budget: float = 0.0
    currency: str = "USD"
    start_date: date | None = None
    target_end_date: date | None = None
    initial_tasks: list[ProjectTaskCreate] | None = None
    initial_milestones: list[MilestoneCreate] | None = None


class ProjectTaskResponse(BaseModel):
    id: str
    project_id: str
    milestone_id: str | None
    title: str
    description: str | None
    status: str
    priority: str
    due_date: date | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MilestoneResponse(BaseModel):
    id: str
    project_id: str
    title: str
    description: str | None
    status: str
    due_date: date | None
    sequence_order: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProjectResponse(BaseModel):
    id: str
    organization_id: str
    deal_id: str | None
    lead_id: str | None
    name: str
    description: str | None
    client_name: str
    client_email: str | None
    status: str
    budget: float
    currency: str
    start_date: date | None
    target_end_date: date | None
    completed_at: datetime | None
    created_at: datetime
    milestones: list[MilestoneResponse] = []
    tasks: list[ProjectTaskResponse] = []

    model_config = ConfigDict(from_attributes=True)
