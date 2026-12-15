"""Request models for portal configuration and public portal access."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

PortalType = Literal["customer", "partner", "vendor"]
DealStatus = Literal["submitted", "under_review", "approved", "rejected", "closed_won", "closed_lost"]
ComplianceStatus = Literal["submitted", "under_review", "approved", "rejected"]


class PortalConfigCreate(BaseModel):
    portal_type: PortalType = "customer"
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]*$")
    description: str | None = Field(default=None, max_length=4000)
    welcome_message: str | None = Field(default=None, max_length=4000)
    theme_color: str | None = Field(default=None, max_length=20)
    enabled_modules: list[str] = Field(default_factory=list)
    custom_navigation: list[dict] = Field(default_factory=list)
    is_active: bool = True


class PortalConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    welcome_message: str | None = Field(default=None, max_length=4000)
    theme_color: str | None = Field(default=None, max_length=20)
    enabled_modules: list[str] | None = None
    custom_navigation: list[dict] | None = None
    is_active: bool | None = None


class PortalInvitationCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    name: str | None = Field(default=None, max_length=200)
    company_name: str | None = Field(default=None, max_length=300)
    expires_days: int = Field(default=14, ge=1, le=90)


class PortalMemberCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)
    company_name: str | None = Field(default=None, max_length=300)


class PortalAcceptRequest(BaseModel):
    token: str = Field(min_length=10, max_length=500)
    display_name: str | None = Field(default=None, max_length=200)
    company_name: str | None = Field(default=None, max_length=300)


class PublicPortalTicketCreate(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=8000)
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    category: str = Field(default="technical", max_length=64)
    product_affected: str | None = Field(default=None, max_length=120)


class PublicPartnerDealCreate(BaseModel):
    company_name: str = Field(min_length=1, max_length=300)
    contact_name: str | None = Field(default=None, max_length=200)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=60)
    deal_value_cents: int = Field(default=0, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    notes: str | None = Field(default=None, max_length=4000)
    expected_close_date: date | None = None


class PublicVendorComplianceCreate(BaseModel):
    document_type: str = Field(default="other", max_length=40)
    document_number: str | None = Field(default=None, max_length=120)
    valid_until: date | None = None
    notes: str | None = Field(default=None, max_length=4000)
    reference_url: str | None = Field(default=None, max_length=500)


class DealReviewRequest(BaseModel):
    status: DealStatus
    review_note: str | None = Field(default=None, max_length=2000)


class ComplianceReviewRequest(BaseModel):
    status: ComplianceStatus
    review_note: str | None = Field(default=None, max_length=2000)
