from typing import Any
from pydantic import BaseModel, Field


# ------------------------------------------------------------------------------
# Google Maps Geo-Prospecting
# ------------------------------------------------------------------------------
class MapsSearchRequest(BaseModel):
    query: str = Field(..., description="Business category or search term e.g. 'Logistics & Warehousing' or 'Precision CNC Machining'")
    location: str = Field(..., description="Target locality, city or industrial estate e.g. 'Peenya, Bengaluru' or 'MIDC Chakan, Pune'")
    radius_km: int = Field(default=15, ge=1, le=100, description="Search radius in kilometers")
    place_type: str | None = Field(default=None, description="Optional Google Places category")


class EnrichedPerson(BaseModel):
    name: str
    title: str
    email: str | None = None
    phone: str | None = None
    linkedin_url: str | None = None
    seniority: str = "Director"
    source: str = "Apollo & Clay Waterfall"
    confidence: float = 0.92


class MapsPlaceLead(BaseModel):
    place_id: str
    name: str
    formatted_address: str
    locality: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    rating: float | None = None
    user_ratings_total: int | None = None
    phone_number: str | None = None
    website: str | None = None
    domain: str | None = None
    business_status: str = "OPERATIONAL"
    types: list[str] = Field(default_factory=list)
    lat: float | None = None
    lng: float | None = None
    enriched_people: list[EnrichedPerson] = Field(default_factory=list)
    verified_gstin: str | None = None
    annual_revenue_estimate: str | None = None


# ------------------------------------------------------------------------------
# Apollo People & Buying Committee Prospector
# ------------------------------------------------------------------------------
class ApolloSearchRequest(BaseModel):
    titles: list[str] = Field(default_factory=lambda: ["founder", "ceo", "vp", "director", "managing director"])
    industries: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    domain: str | None = None
    company_name: str | None = None
    page: int = 1
    per_page: int = 15


class ApolloPersonLead(BaseModel):
    id: str
    name: str
    first_name: str | None = None
    last_name: str | None = None
    title: str
    seniority: str
    department: str
    organization_name: str
    organization_domain: str | None = None
    email: str | None = None
    email_status: str = "verified"
    phone_numbers: list[str] = Field(default_factory=list)
    linkedin_url: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    annual_revenue: str | None = None
    employee_count: int | None = None


# ------------------------------------------------------------------------------
# Clay Multi-Provider Waterfall Enrichment
# ------------------------------------------------------------------------------
class ClayWaterfallStep(BaseModel):
    step_number: int
    provider: str
    action: str
    status: str
    data_retrieved: dict[str, Any] = Field(default_factory=dict)


class ClayWaterfallRequest(BaseModel):
    records: list[dict[str, Any]] = Field(..., description="List of companies or people to enrich through the multi-provider waterfall")


class ClayWaterfallResult(BaseModel):
    domain: str
    company_name: str
    person_name: str | None = None
    title: str | None = None
    work_email: str | None = None
    email_deliverability: str = "valid"
    phone_number: str | None = None
    waterfall_steps: list[ClayWaterfallStep] = Field(default_factory=list)
    confidence_score: float = 0.95
    tech_stack: list[str] = Field(default_factory=list)
    mca_cin: str | None = None
    gstin: str | None = None


# Batch Import into InsightPilots CRM
# ------------------------------------------------------------------------------
class ImportProspectItem(BaseModel):
    company_name: str
    domain: str | None = None
    industry: str | None = None
    location: str | None = None
    revenue: str | None = None
    phone: str | None = None
    email: str | None = None
    source: str = "prospecting_radar"
    source_detail: str | None = None
    key_person_name: str | None = None
    key_person_title: str | None = None
    key_person_phone: str | None = None
    key_person_email: str | None = None
    extra_metadata: dict[str, Any] = Field(default_factory=dict)


class BatchImportRequest(BaseModel):
    prospects: list[ImportProspectItem]
    target_lifecycle: str = "lead"


# ------------------------------------------------------------------------------
# GLEIF Global Legal Entity Identifier registry (open data, no API key)
# ------------------------------------------------------------------------------
class GleifSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=200, description="Legal entity name fragment")
    jurisdiction: str | None = Field(default=None, max_length=4, description="ISO-3166 alpha-2 country code, e.g. 'US', 'GB', 'IN'")
    limit: int = Field(default=10, ge=1, le=50)


# ------------------------------------------------------------------------------
# SEC EDGAR filings search (free public data, no API key; requires User-Agent)
# ------------------------------------------------------------------------------
class EdgarSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=200, description="Company name fragment")
    limit: int = Field(default=10, ge=1, le=25)


class EdgarEntityLead(BaseModel):
    """A registrant record sourced from SEC EDGAR submissions data.

    Only fields EDGAR actually publishes are populated; nothing is inferred.
    """
    cik: str
    name: str
    tickers: list[str] = Field(default_factory=list)
    exchanges: list[str] = Field(default_factory=list)
    sic: str | None = None
    sic_description: str | None = None
    state_of_incorporation: str | None = None
    fiscal_year_end: str | None = None
    entity_type: str | None = None
    former_names: list[str] = Field(default_factory=list)
    source: str = "sec_edgar"
    source_url: str | None = None


class GleifEntityLead(BaseModel):
    """A legal entity record sourced directly from the GLEIF registry.

    Only fields GLEIF actually publishes are populated; nothing is inferred.
    """
    lei: str
    legal_name: str
    jurisdiction: str | None = None
    legal_address: str | None = None
    headquarters_address: str | None = None
    entity_status: str | None = None
    registration_status: str | None = None
    initial_registration_date: str | None = None
    company_number: str | None = None
    other_names: list[str] = Field(default_factory=list)
    source: str = "gleif"
    source_url: str | None = None
