"""Request models for LinkedIn integration endpoints."""

from typing import Literal

from pydantic import BaseModel, Field


class LinkedInPostRequest(BaseModel):
    text: str = Field(min_length=1, max_length=3000)
    visibility: Literal["PUBLIC", "CONNECTIONS"] = "PUBLIC"


class LinkedInOrgPostRequest(LinkedInPostRequest):
    organization_id: str = Field(min_length=1, max_length=40)
