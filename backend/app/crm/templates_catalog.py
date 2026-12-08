"""Industry-Specific Operating CRM Templates.

Provides pre-packaged sales and commercial workflows tailored for:
1. Manufacturing & Industrial Automation (Inquiry -> Specs -> GST Quote -> PO -> Dispatch -> AMC)
2. IT Services & SaaS Consulting (Discovery -> SOW -> Proposal -> MSA -> Sprint Delivery)
3. Logistics & Distribution (Shipper Lead -> Fleet Sizing -> Rate Card -> Tender -> Onboarding)
4. Real Estate & Construction (Enquiry -> Site Visit -> Negotiation -> Booking Token -> Registration)
5. Healthcare & Medical Equipment (Hospital Lead -> Demo -> Regulatory Clearance -> Quote -> Install)
"""
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Organization
from app.crm.models import Pipeline, PipelineStage


INDUSTRY_TEMPLATES: dict[str, dict[str, Any]] = {
    "manufacturing": {
        "id": "manufacturing",
        "name": "Manufacturing & Industrial Automation",
        "description": "Engineered for component manufacturers, OEMs, machine builders, and industrial distributors.",
        "stages": [
            {"name": "New Technical Inquiry", "probability": 10, "is_won": False, "is_lost": False},
            {"name": "Specs & Drawing Review", "probability": 25, "is_won": False, "is_lost": False},
            {"name": "Sampling / Feasibility Trial", "probability": 50, "is_won": False, "is_lost": False},
            {"name": "GST Quotation Submitted", "probability": 75, "is_won": False, "is_lost": False},
            {"name": "Commercial Negotiation", "probability": 90, "is_won": False, "is_lost": False},
            {"name": "Purchase Order Received", "probability": 100, "is_won": True, "is_lost": False},
            {"name": "Disqualified / Tender Lost", "probability": 0, "is_won": False, "is_lost": True},
        ],
        "custom_fields": [
            {"name": "Machine / Product Code", "field_type": "text"},
            {"name": "Order Quantity / Batch Size", "field_type": "number"},
            {"name": "GSTIN / Tax ID", "field_type": "text"},
            {"name": "Delivery Lead Time (Weeks)", "field_type": "number"},
            {"name": "Plant Delivery Location", "field_type": "text"},
        ],
        "workflows": [
            {"name": "Auto-WhatsApp Catalog on New RFQ", "trigger": "lead_created"},
            {"name": "Quote Expiry & Followup Alert", "trigger": "quote_sent"},
            {"name": "Annual Maintenance (AMC) Warranty Renewal", "trigger": "order_completed"},
        ],
    },
    "it_services": {
        "id": "it_services",
        "name": "IT Services, SaaS & Consulting",
        "description": "Tailored for software agencies, cloud consultancies, systems integrators, and SaaS vendors.",
        "stages": [
            {"name": "Discovery Call Scheduled", "probability": 15, "is_won": False, "is_lost": False},
            {"name": "Scope of Work (SOW) Scoping", "probability": 35, "is_won": False, "is_lost": False},
            {"name": "Architecture & Commercial Proposal", "probability": 60, "is_won": False, "is_lost": False},
            {"name": "Legal Review & MSA Signing", "probability": 85, "is_won": False, "is_lost": False},
            {"name": "Deal Closed / Won", "probability": 100, "is_won": True, "is_lost": False},
            {"name": "Closed Lost", "probability": 0, "is_won": False, "is_lost": True},
        ],
        "custom_fields": [
            {"name": "Tech Stack / Cloud Provider", "field_type": "text"},
            {"name": "Contract Duration (Months)", "field_type": "number"},
            {"name": "Billing Model (Fixed / T&M)", "field_type": "dropdown"},
        ],
        "workflows": [
            {"name": "Pre-Call Brief Generation with Claude AI", "trigger": "meeting_booked"},
            {"name": "Contract Stalled Re-Engagement", "trigger": "stage_stalled"},
        ],
    },
    "logistics": {
        "id": "logistics",
        "name": "Logistics, Fleet & Freight Distribution",
        "description": "Optimized for 3PL providers, fleet operators, warehouse distributors, and freight forwarders.",
        "stages": [
            {"name": "Shipper Inquiry", "probability": 10, "is_won": False, "is_lost": False},
            {"name": "Route & Freight Sizing", "probability": 30, "is_won": False, "is_lost": False},
            {"name": "Rate Card Quoted", "probability": 55, "is_won": False, "is_lost": False},
            {"name": "Trial Consignment / SLA Pilot", "probability": 80, "is_won": False, "is_lost": False},
            {"name": "Enterprise Contract Active", "probability": 100, "is_won": True, "is_lost": False},
            {"name": "Lost / Rate Uncompetitive", "probability": 0, "is_won": False, "is_lost": True},
        ],
        "custom_fields": [
            {"name": "Origin & Destination Lanes", "field_type": "text"},
            {"name": "Monthly Tonnage / Volume", "field_type": "number"},
            {"name": "Vehicle Type Required", "field_type": "dropdown"},
        ],
        "workflows": [
            {"name": "Instant Rate Card Email Dispatch", "trigger": "inquiry_received"},
            {"name": "Proof-of-Delivery SLA Check", "trigger": "delivery_completed"},
        ],
    },
    "real_estate": {
        "id": "real_estate",
        "name": "Real Estate & Commercial Infrastructure",
        "description": "Designed for commercial brokers, industrial land developers, builders, and realtors.",
        "stages": [
            {"name": "Buyer / Tenant Inquiry", "probability": 10, "is_won": False, "is_lost": False},
            {"name": "Site Visit Scheduled", "probability": 30, "is_won": False, "is_lost": False},
            {"name": "Site Visit Completed", "probability": 55, "is_won": False, "is_lost": False},
            {"name": "Price & Floor Plan Negotiation", "probability": 75, "is_won": False, "is_lost": False},
            {"name": "Token Advance & Booking", "probability": 100, "is_won": True, "is_lost": False},
            {"name": "Dropped / Budget Mismatch", "probability": 0, "is_won": False, "is_lost": True},
        ],
        "custom_fields": [
            {"name": "Property Unit / Square Footage", "field_type": "text"},
            {"name": "Budget Range", "field_type": "text"},
            {"name": "Preferred Location / Sector", "field_type": "text"},
        ],
        "workflows": [
            {"name": "WhatsApp Site Visit Confirmation & Location Pin", "trigger": "visit_booked"},
            {"name": "Post-Visit 24H Feedback Collection", "trigger": "visit_completed"},
        ],
    },
    "healthcare": {
        "id": "healthcare",
        "name": "Healthcare & Medical Equipment",
        "description": "Configured for medical device manufacturers, lab suppliers, pharma, and hospital equipment.",
        "stages": [
            {"name": "Hospital / Clinic Inquiry", "probability": 10, "is_won": False, "is_lost": False},
            {"name": "Clinical Demo & Spec Evaluation", "probability": 35, "is_won": False, "is_lost": False},
            {"name": "Regulatory & Biomedical Clearance", "probability": 65, "is_won": False, "is_lost": False},
            {"name": "Commercial Quotation & Warranty", "probability": 85, "is_won": False, "is_lost": False},
            {"name": "Equipment Installed & Commissioned", "probability": 100, "is_won": True, "is_lost": False},
            {"name": "Disqualified", "probability": 0, "is_won": False, "is_lost": True},
        ],
        "custom_fields": [
            {"name": "Hospital Department", "field_type": "text"},
            {"name": "Biomedical Compliance Standard", "field_type": "text"},
            {"name": "Warranty Period (Years)", "field_type": "number"},
        ],
        "workflows": [
            {"name": "Compliance Brochure Auto-Send", "trigger": "lead_created"},
            {"name": "Preventive Maintenance Calibration Alert", "trigger": "installation_complete"},
        ],
    },
}


def list_templates() -> list[dict[str, Any]]:
    return list(INDUSTRY_TEMPLATES.values())


def apply_industry_template(session: Session, organization_id: str, template_id: str) -> dict[str, Any]:
    """Apply an industry-specific operating template to an organization's sales pipeline."""
    tmpl = INDUSTRY_TEMPLATES.get(template_id.lower())
    if not tmpl:
        raise LookupError(f"Industry template '{template_id}' not found. Available: {list(INDUSTRY_TEMPLATES.keys())}")

    # Look for or create pipeline
    pipeline = session.scalar(
        select(Pipeline).where(
            Pipeline.organization_id == organization_id,
            Pipeline.name == tmpl["name"],
        )
    )
    if not pipeline:
        pipeline = Pipeline(
            organization_id=organization_id,
            name=tmpl["name"],
            description=tmpl["description"],
            is_default=True,
        )
        session.add(pipeline)
        session.flush()

    # Clear existing stages or add new ones
    existing_stages = {s.name: s for s in pipeline.stages}
    created_stages = []

    for idx, s_data in enumerate(tmpl["stages"]):
        stage = existing_stages.get(s_data["name"])
        if not stage:
            stage = PipelineStage(
                pipeline_id=pipeline.id,
                name=s_data["name"],
                position=idx,
                probability=s_data["probability"],
                is_won=s_data["is_won"],
                is_lost=s_data["is_lost"],
            )
            session.add(stage)
            created_stages.append(s_data["name"])
        else:
            stage.position = idx
            stage.probability = s_data["probability"]
            stage.is_won = s_data["is_won"]
            stage.is_lost = s_data["is_lost"]

    session.commit()
    session.refresh(pipeline)

    return {
        "success": True,
        "template_id": tmpl["id"],
        "template_name": tmpl["name"],
        "pipeline_id": pipeline.id,
        "stages_configured": [s.name for s in pipeline.stages],
        "custom_fields_suggested": tmpl["custom_fields"],
        "workflows_suggested": tmpl["workflows"],
        "message": f"Successfully applied '{tmpl['name']}' template with {len(pipeline.stages)} stages.",
    }
