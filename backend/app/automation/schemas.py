"""Pydantic schemas for Automation Workflows and Journeys (Release 5)."""
from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class NodeCreate(BaseModel):
    id: str | None = None
    node_type: str = Field(..., description="trigger | delay | condition | action | approval_gate")
    name: str
    action_type: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    next_node_id: str | None = None
    alternate_node_id: str | None = None
    position_x: int = 0
    position_y: int = 0


class WorkflowCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: str | None = None
    trigger_type: str = Field(..., description="lead_created | form_submitted | stage_changed | reply_received | score_changed | manual")
    trigger_config: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = False
    nodes: list[NodeCreate] = Field(default_factory=list)


class WorkflowUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    trigger_type: str | None = None
    trigger_config: dict[str, Any] | None = None
    is_active: bool | None = None
    nodes: list[NodeCreate] | None = None


class ApprovalResolveRequest(BaseModel):
    action: str = Field(..., description="approve | reject")
    decision_note: str | None = None


class SegmentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str | None = None
    rules: dict[str, Any] = Field(default_factory=dict, description="e.g. {'min_score': 50, 'lifecycle_stage': 'lead', 'industry': 'Automotive'}")


class TestRunRequest(BaseModel):
    lead_id: str
