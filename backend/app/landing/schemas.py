"""Pydantic schemas for the landing-pages module."""
import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.advertising.schemas import UTM, WebsiteSubmission

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_SECTIONS = 40

# Section types the public renderer knows how to display. Raw HTML is
# intentionally not supported: every section is rendered with escaping.
SECTION_TYPES = {
    "hero",
    "text",
    "features",
    "testimonials",
    "stats",
    "image",
    "cta",
    "form",
    "divider",
}


class LandingPageCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    slug: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    sections: list[dict] = Field(default_factory=list, max_length=MAX_SECTIONS)
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=500)
    theme: dict = Field(default_factory=dict)
    form_id: str | None = Field(default=None, max_length=36)
    requires_consent: bool = True
    success_message: str | None = Field(default=None, max_length=300)
    redirect_url: str | None = Field(default=None, max_length=500)
    status: str = Field(default="draft", pattern="^(draft|published|archived)$")


class LandingPageUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    slug: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    sections: list[dict] | None = Field(default=None, max_length=MAX_SECTIONS)
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=500)
    theme: dict | None = None
    form_id: str | None = Field(default=None, max_length=36)
    requires_consent: bool | None = None
    success_message: str | None = Field(default=None, max_length=300)
    redirect_url: str | None = Field(default=None, max_length=500)
    status: str | None = Field(default=None, pattern="^(draft|published|archived)$")


class LandingPageOut(BaseModel):
    id: str
    organization_id: str
    slug: str
    title: str
    status: str
    description: str | None
    sections: list
    seo_title: str | None
    seo_description: str | None
    theme: dict
    form_id: str | None
    requires_consent: bool
    success_message: str | None
    redirect_url: str | None
    view_count: int
    submission_count: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class LandingPageEventIn(BaseModel):
    event_type: str = Field(pattern="^(view|cta_click|submit)$")
    label: str | None = Field(default=None, max_length=300)
    utm: UTM = Field(default_factory=UTM)
    referrer: str | None = Field(default=None, max_length=2000)


class LandingPagePublicOut(BaseModel):
    """Public render payload — never exposes internal ids or tenant data."""

    slug: str
    title: str
    description: str | None
    sections: list
    seo_title: str | None
    seo_description: str | None
    theme: dict
    form: dict | None
    requires_consent: bool
    success_message: str | None
    redirect_url: str | None


class LandingSubmission(WebsiteSubmission):
    """Public form submission; adds the page slug as landing context."""

    page_slug: str | None = Field(default=None, max_length=120)

    @field_validator("page_slug")
    @classmethod
    def _slug_ok(cls, v: str | None) -> str | None:
        if v is not None and not SLUG_RE.match(v):
            raise ValueError("Invalid page slug.")
        return v
