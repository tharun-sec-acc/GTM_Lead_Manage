"""Notification API schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class NotificationItem(BaseModel):
    id: str
    category: str
    severity: str  # high | normal | low
    title: str
    body: str
    link: str
    entity_type: str
    entity_id: str
    created_at: datetime
    unread: bool = True


class NotificationListResponse(BaseModel):
    items: list[NotificationItem]
    next_before: Optional[str] = None
    unread_only: bool = False
    generated_at: datetime


class NotificationSummaryResponse(BaseModel):
    total_unread: int
    by_category: dict[str, int]
    categories: dict[str, dict]
    generated_at: datetime


class MarkReadRequest(BaseModel):
    # Omit or pass null/empty to mark every category read.
    categories: Optional[list[str]] = Field(default=None)
    # Optional: mark read only up to this timestamp (defaults to now).
    upto: Optional[datetime] = None


class MarkReadResponse(BaseModel):
    marked: int
    categories: list[str]
    last_seen_at: datetime
