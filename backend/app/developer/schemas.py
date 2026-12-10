"""Pydantic schemas for scoped developer API keys."""
import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

SCOPE_RE = re.compile(r"^[a-z][a-z0-9_]*:[a-z][a-z0-9_]*$")
MAX_SCOPES = 50


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scopes: list[str] = Field(default_factory=list, max_length=MAX_SCOPES)
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)

    @field_validator("scopes")
    @classmethod
    def _valid_scopes(cls, v: list[str]) -> list[str]:
        cleaned = []
        for s in v:
            s = s.strip().lower()
            if not SCOPE_RE.match(s):
                raise ValueError(f"Invalid scope '{s}'. Expected format 'resource:action' (e.g. leads:read).")
            if s not in cleaned:
                cleaned.append(s)
        return cleaned


class ApiKeyRotate(BaseModel):
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class ApiKeyOut(BaseModel):
    id: str
    organization_id: str
    name: str
    key_prefix: str
    scopes: list
    created_by: str | None
    last_used_at: datetime | None
    request_count: int = 0
    expires_at: datetime | None
    revoked_at: datetime | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ApiKeyCreatedOut(ApiKeyOut):
    """Returned once at creation/rotation — contains the plaintext key."""

    api_key: str
