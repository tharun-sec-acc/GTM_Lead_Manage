"""Request models for industry edition configuration updates."""

from pydantic import BaseModel, Field


class IndustryConfigUpdate(BaseModel):
    terminology: dict[str, str] | None = Field(default=None)
    qualification_fields: list[str] | None = None
    enabled_modules: list[str] | None = None
    dashboard_widgets: list[str] | None = None
