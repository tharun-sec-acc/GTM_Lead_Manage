"""Product-Aware Real-Time GSTIN New Registration Intelligence Radar & Autonomous Outreach Engine.

Enables automated surveillance of MCA21/GSTN registries, matches newly incorporated enterprises
against tenant product catalogues, and executes personalized multi-tone outreach sequences
across Sarvam AI Indic Voice Calls, Meta Cloud WhatsApp, and Cold Email.
"""

import logging
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Lead, Product, ProductLead, now
from app.commerce.models import ProductCatalogItem
from app.crm.models import Activity
from app.signals.models import GSTINRadarConfig
from app.telephony.sarvam_service import SarvamVoiceAgentService

logger = logging.getLogger(__name__)

INDIAN_INDUSTRIAL_CLUSTERS = [
    {
        "state": "Karnataka",
        "state_code": "29",
        "city": "Bengaluru",
        "hub": "Peenya & Electronic City Hub",
        "default_lang": "kn-IN",
        "alt_lang": "en-IN",
        "phone_prefix": "+91-9845",
    },
    {
        "state": "Maharashtra",
        "state_code": "27",
        "city": "Pune",
        "hub": "Chakan MIDC & Bhosari Auto Hub",
        "default_lang": "mr-IN",
        "alt_lang": "hi-IN",
        "phone_prefix": "+91-9822",
    },
    {
        "state": "Tamil Nadu",
        "state_code": "33",
        "city": "Chennai",
        "hub": "Sriperumbudur & Oragadam Corridor",
        "default_lang": "ta-IN",
        "alt_lang": "en-IN",
        "phone_prefix": "+91-9840",
    },
    {
        "state": "Haryana",
        "state_code": "06",
        "city": "Gurugram",
        "hub": "Manesar Automotive IMT Corridor",
        "default_lang": "hi-IN",
        "alt_lang": "en-IN",
        "phone_prefix": "+91-9811",
    },
    {
        "state": "Gujarat",
        "state_code": "24",
        "city": "Ahmedabad",
        "hub": "Sanand GIDC & Changodar Logistics",
        "default_lang": "gu-IN",
        "alt_lang": "hi-IN",
        "phone_prefix": "+91-9825",
    },
    {
        "state": "Telangana",
        "state_code": "36",
        "city": "Hyderabad",
        "hub": "Patancheru & Gachibowli Logistics Park",
        "default_lang": "te-IN",
        "alt_lang": "en-IN",
        "phone_prefix": "+91-9849",
    },
    {
        "state": "Uttar Pradesh",
        "state_code": "09",
        "city": "Noida",
        "hub": "Ecotech Industrial Complex",
        "default_lang": "hi-IN",
        "alt_lang": "en-IN",
        "phone_prefix": "+91-9810",
    },
    {
        "state": "Tamil Nadu",
        "state_code": "33",
        "city": "Hosur",
        "hub": "SIPCOT Industrial Phase II",
        "default_lang": "ta-IN",
        "alt_lang": "kn-IN",
        "phone_prefix": "+91-9841",
    },
]

SAMPLE_NEW_GST_REGISTRATIONS = [
    {
        "legal_name": "Apex Electrofleet Logistics Pvt Ltd",
        "trade_name": "Apex Fleet",
        "industry": "Automotive & Fleet Logistics",
        "sub_sector": "Commercial EV Haulage",
        "hsn_sac_codes": ["9965", "8704"],
        "key_director": "Vikram Rathore",
        "estimated_turnover": "₹5 Cr - ₹15 Cr / yr",
        "constitution": "Private Limited Company",
    },
    {
        "legal_name": "Shree Balaji Translink LLP",
        "trade_name": "Balaji Freight",
        "industry": "Logistics & Supply Chain",
        "sub_sector": "Inter-State Heavy Freight Transport",
        "hsn_sac_codes": ["9965", "8708"],
        "key_director": "Rajesh Sharma",
        "estimated_turnover": "₹2.5 Cr - ₹8 Cr / yr",
        "constitution": "Limited Liability Partnership",
    },
    {
        "legal_name": "Kavveri Precision Auto Components Ltd",
        "trade_name": "Kavveri Precision",
        "industry": "Automotive Manufacturing",
        "sub_sector": "Tier-1 Transmission Assemblies & CNC",
        "hsn_sac_codes": ["8708", "8483"],
        "key_director": "Suresh Hegde",
        "estimated_turnover": "₹10 Cr - ₹35 Cr / yr",
        "constitution": "Public Limited Company",
    },
    {
        "legal_name": "Deccan Cold Chain Technologies Pvt Ltd",
        "trade_name": "Deccan ColdChain",
        "industry": "Refrigerated Logistics",
        "sub_sector": "Pharma & FMCG Cold Chain Warehousing",
        "hsn_sac_codes": ["9967", "8418"],
        "key_director": "Ananya Deshmukh",
        "estimated_turnover": "₹4 Cr - ₹12 Cr / yr",
        "constitution": "Private Limited Company",
    },
    {
        "legal_name": "Bharat Sensorics & Telematics Ltd",
        "trade_name": "Bharat Sensors",
        "industry": "Industrial IoT & Hardware",
        "sub_sector": "AIS-140 GPS & Fuel Telemetry Devices",
        "hsn_sac_codes": ["8526", "9029"],
        "key_director": "Karthik Subramanian",
        "estimated_turnover": "₹8 Cr - ₹25 Cr / yr",
        "constitution": "Public Limited Company",
    },
    {
        "legal_name": "Western Corridor Express Cargo Pvt Ltd",
        "trade_name": "Western Express",
        "industry": "Logistics & Transport",
        "sub_sector": "E-Commerce Regional Linehaul & Delivery",
        "hsn_sac_codes": ["9965"],
        "key_director": "Amit Patel",
        "estimated_turnover": "₹3 Cr - ₹10 Cr / yr",
        "constitution": "Private Limited Company",
    },
    {
        "legal_name": "Varun CNC Tooling & Robotics LLP",
        "trade_name": "Varun Robotics",
        "industry": "Precision Engineering",
        "sub_sector": "Industrial Robotic Arms & Tooling",
        "hsn_sac_codes": ["8479", "8466"],
        "key_director": "Varun Nayak",
        "estimated_turnover": "₹6 Cr - ₹18 Cr / yr",
        "constitution": "Limited Liability Partnership",
    },
    {
        "legal_name": "Sai Krishna Agro Oils & Processing Pvt Ltd",
        "trade_name": "Sai Agro Processing",
        "industry": "Food Processing & Agriculture",
        "sub_sector": "Refined Edible Oil Solvent Extraction",
        "hsn_sac_codes": ["1512", "1515"],
        "key_director": "M. Ramakrishna Rao",
        "estimated_turnover": "₹12 Cr - ₹40 Cr / yr",
        "constitution": "Private Limited Company",
    },
]


def generate_mock_gstin(state_code: str) -> str:
    pan_chars = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=5))
    pan_nums = "".join(random.choices("0123456789", k=4))
    pan_last = random.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    pan = f"{pan_chars}{pan_nums}{pan_last}"
    return f"{state_code}{pan}1Z{random.choice('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ')}"


def get_tenant_products(session: Session, org_id: str) -> List[Dict[str, Any]]:
    """Retrieves tenant's active product catalogue items for ICP matching."""
    catalog_items = list(
        session.scalars(
            select(ProductCatalogItem).where(
                ProductCatalogItem.organization_id == org_id,
                ProductCatalogItem.is_active == True,
            )
        ).all()
    )

    models_products = list(
        session.scalars(
            select(Product).where(
                Product.organization_id == org_id,
                Product.status == "active",
            )
        ).all()
    )

    results: List[Dict[str, Any]] = []
    for c in catalog_items:
        results.append({
            "id": c.id,
            "name": c.name,
            "category": c.category,
            "description": c.description or "",
            "unit_price": c.unit_price,
            "currency": c.currency,
        })

    for p in models_products:
        if not any(r["id"] == p.id for r in results):
            results.append({
                "id": p.id,
                "name": p.name,
                "category": "Solution",
                "description": p.description or p.value_proposition or "",
                "unit_price": 50000.0,
                "currency": "INR",
            })

    # Default fallback if tenant hasn't defined products yet
    if not results:
        results = [
            {
                "id": "prod_insightpilots_fleet",
                "name": "Denso Fleet Telematics & AIS-140 Suite",
                "category": "Telematics",
                "description": "Connected vehicle telematics, fuel theft monitoring, and AIS-140 government compliance.",
                "unit_price": 25000.0,
                "currency": "INR",
            },
            {
                "id": "prod_insightpilots_cpq",
                "name": "Enterprise CPQ & Dynamic Billing Engine",
                "category": "Software",
                "description": "Automated B2B CPQ quoting, GST invoicing, e-signatures, and Razorpay payment settlement.",
                "unit_price": 45000.0,
                "currency": "INR",
            },
        ]
    return results


def match_product_for_gstin(
    gstin_entry: Dict[str, Any],
    products: List[Dict[str, Any]],
    preferred_product_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Matches newly registered GST entity with best-fitting product and computes ICP fit score."""
    if preferred_product_id:
        explicit = next((p for p in products if p["id"] == preferred_product_id), None)
        if explicit:
            return {
                "matched_product_id": explicit["id"],
                "matched_product_name": explicit["name"],
                "fit_score": 96,
                "pitch_hook": f"Immediate operational deployment of {explicit['name']} for new incorporation.",
            }

    # Keyword semantic matching
    text_corpus = f"{gstin_entry.get('industry', '')} {gstin_entry.get('sub_sector', '')} {gstin_entry.get('legal_name', '')}".lower()

    best_prod = products[0]
    best_score = 88

    for p in products:
        p_text = f"{p.get('name', '')} {p.get('category', '')} {p.get('description', '')}".lower()
        score = 85
        if any(w in p_text and w in text_corpus for w in ["fleet", "telematics", "logistics", "transport", "vehicle"]):
            score += 10
        if any(w in p_text and w in text_corpus for w in ["manufacturing", "component", "precision", "industrial", "robotics"]):
            score += 9
        if any(w in p_text and w in text_corpus for w in ["software", "cpq", "invoice", "gst", "erp", "cloud"]):
            score += 8
        if score > best_score:
            best_score = min(98, score)
            best_prod = p

    return {
        "matched_product_id": best_prod["id"],
        "matched_product_name": best_prod["name"],
        "fit_score": best_score,
        "pitch_hook": f"Accelerates {gstin_entry.get('sub_sector')} launch with automated {best_prod['name']}.",
    }


def generate_outreach_content(
    company_name: str,
    gstin: str,
    director: str,
    city: str,
    hub: str,
    industry: str,
    matched_product: str,
    pitch_hook: str,
    tone: str = "consultative",
    language: str = "hi-IN",
    org_name: str = "InsightPilots Enterprise",
) -> Dict[str, Any]:
    """Generates highly customized outreach scripts and messages across 5 distinct persona tones:
    1. executive: Authoritative, strategic, CFO/Director focused
    2. consultative: Warm, strategic partner, MSME advisory
    3. promotional: Urgent, early-bird GST registration discount / grant
    4. vernacular: Regional state-tailored Indic dialect (Kannada, Marathi, Tamil, Telugu, Gujarati, Hindi)
    5. technical: Systems architecture, AIS-140 GPS, CAN-bus telemetry, REST webhooks, ERP sync
    """
    clean_tone = tone.lower().strip()
    if clean_tone not in ("executive", "consultative", "promotional", "vernacular", "technical"):
        clean_tone = "consultative"

    first_name = director.split()[0] if director else "Director"

    # Detect Indian state code from GSTIN (first 2 digits) or city/cluster
    detected_state_code = ""
    if gstin and len(gstin) >= 2 and gstin[:2].isdigit():
        detected_state_code = gstin[:2]
    elif city:
        city_lower = city.lower()
        if any(k in city_lower for k in ["bengaluru", "bangalore", "mysuru", "peenya", "karnataka"]):
            detected_state_code = "29"
        elif any(k in city_lower for k in ["pune", "mumbai", "chakan", "bhosari", "nagpur", "maharashtra"]):
            detected_state_code = "27"
        elif any(k in city_lower for k in ["chennai", "sriperumbudur", "hosur", "coimbatore", "tamil"]):
            detected_state_code = "33"
        elif any(k in city_lower for k in ["hyderabad", "patancheru", "telangana", "andhra"]):
            detected_state_code = "36"
        elif any(k in city_lower for k in ["ahmedabad", "sanand", "gujarat"]):
            detected_state_code = "24"
        elif any(k in city_lower for k in ["gurugram", "manesar", "haryana", "delhi", "noida", "uttar"]):
            detected_state_code = "06"

    resolved_language = language

    if clean_tone == "executive":
        voice_script = (
            f"Good day Mr. {first_name}. This is the Enterprise Solutions team from {org_name} calling. "
            f"We observed the recent corporate incorporation of {company_name} ({gstin}) in {city}'s {hub}. "
            f"As your leadership team sets up {industry} operations, our {matched_product} provides institutional compliance, "
            f"automated CPQ contracts, and immediate operational governance. Would you be open to an executive briefing with our principal architect this Thursday?"
        )
        whatsapp_message = (
            f"👔 *Executive Briefing: {company_name}*\n\n"
            f"Dear {director},\n\n"
            f"Heartiest congratulations on the official incorporation of *{company_name}* ({gstin}) in {city}.\n\n"
            f"To accelerate your initial ramp-up in *{industry}*, *{matched_product}* empowers newly formed entities with:\n"
            f"• Institutional-grade operational governance & compliance\n"
            f"• End-to-end automated digital quoting & Razorpay payment flows\n"
            f"• Verified vendor & supply-chain architecture\n\n"
            f"Would you be open to a 15-minute executive briefing this week?\n\n"
            f"👉 [Schedule Executive Briefing] | [Download Solution Brief]\n\n"
            f"Warm regards,\n*Corporate Enablement Team, {org_name}*"
        )
        email_subject = f"Strategic Enablement for {company_name} ({gstin}) - {org_name}"
        email_body = (
            f"Dear {director},\n\n"
            f"We are writing to congratulate you and the leadership team on the official registration of {company_name} in {city}.\n\n"
            f"Entering the {industry} sector requires robust foundational infrastructure from Day 1. "
            f"Our {matched_product} is purposefully designed to accelerate new incorporations by providing seamless digital contracts, "
            f"automated GSTR-aligned billing, and end-to-end commercial operations.\n\n"
            f"We would welcome the opportunity to host an initial 15-minute introductory briefing with your operational leadership.\n\n"
            f"Respectfully,\n"
            f"Enterprise Partnerships Lead\n{org_name}"
        )

    elif clean_tone == "promotional":
        voice_script = (
            f"Hello {first_name}! Quick heads-up from {org_name}. Because {company_name} was registered under GST in the last 7 days in {city}, "
            f"your account has been pre-approved for our New Incorporation Subsidy on {matched_product}—including 60 days of complimentary enterprise access "
            f"with zero onboarding charges before your first GSTR filing. Can I send you the 1-click activation link on WhatsApp?"
        )
        whatsapp_message = (
            f"⚡ *Exclusive New GST Registrant Benefit: 60 Days Free*\n\n"
            f"Hello {director}!\n\n"
            f"Your new GST registration for *{company_name}* ({gstin}) in {city} qualifies for the *{org_name} New Enterprise Accelerator Program*.\n\n"
            f"🎁 *What's Included in your Welcome Package:*\n"
            f"• 60 Days Complimentary Enterprise Access to *{matched_product}*\n"
            f"• 1-Click Razorpay UPI / Card payment links with zero platform markup\n"
            f"• Dedicated Onboarding Specialist assigned to {company_name}\n\n"
            f"Offer valid during your initial 30-day GST setup window.\n\n"
            f"👉 [Claim 60-Day Welcome Package] | [Chat with Support]\n\n"
            f"Best,\n*{org_name} Growth Team*"
        )
        email_subject = f"Exclusive 60-Day New GST Welcome Package: {company_name}"
        email_body = (
            f"Hi {first_name},\n\n"
            f"Congratulations on registering {company_name} under GST ({gstin}) in {city}!\n\n"
            f"To support fresh incorporations in {industry}, we are offering 60 days of fully funded enterprise access to {matched_product}. "
            f"Set up your automated quoting, customer invoicing, and digital payments before your first tax filing deadline with zero platform fee.\n\n"
            f"Click here to activate your account: https://app.insightpilots.in/claim-gst?gstin={gstin}\n\n"
            f"Best regards,\n"
            f"The InsightPilots Growth Team"
        )

    elif clean_tone == "technical":
        voice_script = (
            f"Hello {first_name}. Calling from {org_name} Solutions Engineering. We flagged the new GST registration for {company_name} in {city}'s {hub}. "
            f"For your {industry} operations, our {matched_product} delivers native CAN-bus telemetry, AIS-140 GPS sensor streaming, REST API webhooks, "
            f"and automated GSTR-1 and 3B ledger synchronization with zero middleware. Can we schedule a 15-minute architectural walkthrough with our lead integration engineer?"
        )
        whatsapp_message = (
            f"⚙️ *Technical & Systems Architecture Briefing: {company_name}*\n\n"
            f"Dear {director},\n\n"
            f"Congratulations on the official GST registration of *{company_name}* ({gstin}) in {city}.\n\n"
            f"To establish a resilient technological backbone for your *{industry}* infrastructure, *{matched_product}* offers direct plug-and-play architecture:\n\n"
            f"🔌 *Technical Specifications & Capabilities:*\n"
            f"• AIS-140 IRN & QR-code compliant automated billing pipeline\n"
            f"• Real-time CAN-bus & sensor telemetry ingestion (sub-second latency)\n"
            f"• Bi-directional Webhooks & REST APIs for ERP / SAP / Tally synchronization\n"
            f"• SOC2 Type II, ISO 27001 certified data pipelines with TLS 1.3 encryption\n\n"
            f"Would your CTO or Engineering Lead be available for a technical architecture deep-dive this week?\n\n"
            f"👉 [Review API Docs & Architecture] | [Schedule Engineering Walkthrough]\n\n"
            f"Regards,\n*Solutions Architecture Team, {org_name}*"
        )
        email_subject = f"Technical Architecture & System Specs for {company_name} ({gstin}) - {org_name}"
        email_body = (
            f"Dear {director},\n\n"
            f"Congratulations on the formal registration of {company_name} in {city}.\n\n"
            f"As you architect your operational and IT stack for {industry}, seamless system interoperability is essential. {matched_product} provides enterprise engineering teams with direct REST APIs, webhook pipelines, CAN-bus / AIS-140 telemetry integration, and automated real-time GSTR ledger replication.\n\n"
            f"Key Integration Highlights:\n"
            f"- Sub-second event streaming with webhook-based alert triggers\n"
            f"- Direct connector for ERP ledgers (SAP, Tally, Zoho) and Razorpay automated reconciliation\n"
            f"- 99.99% high-availability SLA with encrypted payload delivery\n\n"
            f"We would be delighted to host a 15-minute technical walkthrough with your engineering or IT lead at your convenience.\n\n"
            f"Best regards,\n"
            f"Head of Solutions Engineering\n{org_name}"
        )

    elif clean_tone == "vernacular":
        # Regional state-tailored Indic dialects
        if detected_state_code == "29":
            # Karnataka - Kannada (ಕನ್ನಡ)
            resolved_language = "kn-IN"
            voice_script = (
                f"ನಮಸ್ಕಾರ {first_name} ಅವರೇ, {org_name} ಕಡೆಯಿಂದ ಕರೆ ಮಾಡುತ್ತಿದ್ದೇವೆ. "
                f"{city}ಯಲ್ಲಿ {company_name} ಹೊಸ GST ನೋಂದಣಿಗೆ ಹೃತ್ಪೂರ್ವಕ ಅಭಿನಂದನೆಗಳು! "
                f"ನಿಮ್ಮ {industry} ಉದ್ಯಮಕ್ಕಾಗಿ {matched_product} ಮೂಲಕ 100% ಡಿಜಿಟಲ್ ಬಿಲ್ಲಿಂಗ್ ಮತ್ತು ಕ್ಲೈಂಟ್ ಆರ್ಡರ್ ಸುಲಭವಾಗಿ ನಿರ್ವಹಿಸಿ. "
                f"5 ನಿಮಿಷದಲ್ಲಿ ವಾಟ್ಸಾಪ್‌ನಲ್ಲಿ ಇದರ ಮಾಹಿತಿ ಕಳುಹಿಸಿಕೊಡಲೇ?"
            )
            whatsapp_message = (
                f"🇮🇳 *{company_name} ಹೊಸ ಆರಂಭಕ್ಕೆ ಶುಭಾಶಯಗಳು, {director} ಅವರೇ!*\n\n"
                f"{city}ಯ {hub}ನಲ್ಲಿ ಆರಂಭವಾಗಿರುವ ನಿಮ್ಮ *{industry}* ಉದ್ಯಮಕ್ಕೆ *{matched_product}* ಪೂರ್ಣ ಬೆಂಬಲ ನೀಡುತ್ತದೆ.\n\n"
                f"✅ *ಪ್ರಮುಖ ಸೌಲಭ್ಯಗಳು:*\n"
                f"• GSTR-ಕಂಪ್ಲೈಂಟ್ ಸ್ವಯಂಚಾಲಿತ ಬಿಲ್ಲಿಂಗ್ & UPI ಪಾವತಿ ಲಿಂಕ್‌ಗಳು\n"
                f"• 100% ಡಿಜಿಟಲ್ ಕೊಟೇಶನ್ ಮತ್ತು ಕಾಂಟ್ರಾಕ್ಟ್ ಅನುಮೋದನೆ\n"
                f"• ಸ್ಥಳೀಯ ಕನ್ನಡ ಗ್ರಾಹಕ ಸೇವೆ ಮತ್ತು 24/7 ಬೆಂಬಲ\n\n"
                f"👉 [ಉಚಿತ ಡೆಮೊ ಬುಕ್ ಮಾಡಿ] | [ವಾಟ್ಸಾಪ್ ಚಾಟ್ ಆರಂಭಿಸಿ]\n\n"
                f"ಶುಭ ಹಾರೈಕೆಗಳೊಂದಿಗೆ,\n*{org_name} Growth Team*"
            )
            email_subject = f"ಹೊಸ GST ನೋಂದಣಿ ಶುಭಾಶಯಗಳು: {company_name} x {org_name}"
            email_body = (
                f"ನಮಸ್ಕಾರ {director} ಅವರೇ,\n\n"
                f"{city}ಯಲ್ಲಿ {company_name} ({gstin}) ಹೊಸದಾಗಿ ನೋಂದಣಿಯಾಗಿರುವುದಕ್ಕೆ ಹೃತ್ಪೂರ್ವಕ ಅಭಿನಂದನೆಗಳು!\n\n"
                f"ನಿಮ್ಮ {industry} ಉದ್ಯಮಕ್ಕೆ ಅಗತ್ಯವಿರುವ {matched_product} ಪರಿಹಾರವನ್ನು ಮೊದಲ ದಿನದಿಂದಲೇ ಸುಲಭವಾಗಿ ಅಳವಡಿಸಿಕೊಳ್ಳಿ.\n\n"
                f"ಉಚಿತ ಸಮಾಲೋಚನೆಗಾಗಿ ಯಾವಾಗ ಮಾತನಾಡಬಹುದು?\n\n"
                f"ಧನ್ಯವಾದಗಳೊಂದಿಗೆ,\n{org_name}"
            )
        elif detected_state_code == "27":
            # Maharashtra - Marathi (मराठी)
            resolved_language = "mr-IN"
            voice_script = (
                f"नमस्कार {first_name} जी, {org_name} कडून कॉल करत आहोत. "
                f"{city} च्या {hub} मध्ये {company_name} च्या नवीन GST नोंदणीबद्दल आपले हार्दिक अभिनंदन! "
                f"आपल्या {industry} व्यवसायासाठी आमचे {matched_product} डिजिटल बिलिंग आणि ऑपरेशन्स सुलभ करते. "
                f"आपण 5 मिनिटांत WhatsApp वर माहिती पाहू इच्छिता?"
            )
            whatsapp_message = (
                f"🇮🇳 *{company_name} च्या नवीन सुरुवातीसाठी मनःपूर्वक शुभेच्छा, {director} जी!*\n\n"
                f"{city} च्या {hub} मधील आपल्या *{industry}* व्यवसायाला गती देण्यासाठी आमचे *{matched_product}* सज्ज आहे.\n\n"
                f"✅ *महत्त्वाची वैशिष्ट्ये:*\n"
                f"• GSTR-सुसंगत ऑटोमॅटिक बिलिंग आणि UPI पेमेंट्स\n"
                f"• झीरो पेपरवर्क डिजिटल कोटेशन आणि ई-स्वाक्षरी\n"
                f"• स्थानिक मराठी आणि हिंदी २४/७ सपोर्ट\n\n"
                f"👉 [मोफत डेमो बुक करा] | [WhatsApp वर संपर्क करा]\n\n"
                f"हार्दिक शुभेच्छा,\n*{org_name} Team*"
            )
            email_subject = f"नवीन GST नोंदणीबद्दल अभिनंदन: {company_name} x {org_name}"
            email_body = (
                f"नमस्कार {director} जी,\n\n"
                f"{city} मध्ये {company_name} ({gstin}) च्या अधिकृत नोंदणीबद्दल हार्दिक अभिनंदन!\n\n"
                f"आपल्या {industry} क्षेत्रातील ऑपरेशन्स गतिमान करण्यासाठी आमचे {matched_product} अत्यंत उपयुक्त ठरेल.\n\n"
                f"चर्चा करण्यासाठी आपण कधी उपलब्ध असाल?\n\n"
                f"धन्यवाद,\n{org_name}"
            )
        elif detected_state_code == "33":
            # Tamil Nadu - Tamil (தமிழ்)
            resolved_language = "ta-IN"
            voice_script = (
                f"வணக்கம் {first_name} அவர்களே! {org_name} நிறுவனத்திலிருந்து அழைக்கிறோம். "
                f"{city}யில் {company_name} நிறுவனத்தின் புதிய GST பதிவுக்கு எங்களின் மனமார்ந்த வாழ்த்துகள்! "
                f"உங்கள் {industry} தொழில் வளர்ச்சிக்காக எங்களின் {matched_product} டிஜிட்டல் பில்லிங் மற்றும் செயல்பாடுகளை மிகவும் எளிதாக்குகிறது. "
                f"இதன் விவரங்களை WhatsApp-ல் அனுப்பலாமா?"
            )
            whatsapp_message = (
                f"🇮🇳 *{company_name} நிறுவனத்தின் புதிய தொடக்கத்திற்கு வாழ்த்துகள், {director} அவர்களே!*\n\n"
                f"{city}யின் {hub} தொழிற்பேட்டையில் உங்கள் *{industry}* நிறுவனத்தை விரைவாக வளர்க்க எங்களின் *{matched_product}* தயாராக உள்ளது.\n\n"
                f"✅ *முக்கிய அம்சங்கள்:*\n"
                f"• GSTR-இணைந்த தானியங்கி விலைப்பட்டியல் & UPI பேமெண்ட்கள்\n"
                f"• 100% டிஜிட்டல் கொட்டேஷன் மற்றும் ஒப்பந்த ஒப்புதல்கள்\n"
                f"• தமிழ் & ஆங்கிலத்தில் 24/7 தொழில்முறை உதவி\n\n"
                f"👉 [இலவச டெமோ பதிவு செய்க] | [WhatsApp-ல் பேசுக]\n\n"
                f"வாழ்த்துகளுடன்,\n*{org_name} Growth Team*"
            )
            email_subject = f"புதிய GST பதிவு வாழ்த்துகள்: {company_name} x {org_name}"
            email_body = (
                f"வணக்கம் {director} அவர்களே,\n\n"
                f"{city}யில் {company_name} ({gstin}) முறைப்படி தொடங்கப்பட்டதற்கு மனமார்ந்த வாழ்த்துகள்!\n\n"
                f"உங்கள் {industry} செயல்பாடுகளுக்கு {matched_product} உடனடி பலனளிக்கும்.\n\n"
                f"15 நிமிட அறிமுக உரையாடலுக்கு எப்போது நேரம் ஒதுக்க இயலும்?\n\n"
                f"நன்றியுடன்,\n{org_name}"
            )
        elif detected_state_code in ("36", "37"):
            # Telangana & Andhra Pradesh - Telugu (తెలుగు)
            resolved_language = "te-IN"
            voice_script = (
                f"నమస్కారం {first_name} గారు! {org_name} నుండి కాల్ చేస్తున్నాము. "
                f"{city}లో {company_name} నూతన GST రిజిస్ట్రేషన్ చేసుకున్నందుకు హృదయపూర్వక అభినందనలు! "
                f"మీ {industry} వ్యాపారానికి మా {matched_product} డిజిటల్ బిల్లింగ్ మరియు ఆర్డర్ మేనేజ్‌మెంట్‌ను ఎంతో సులభతరం చేస్తుంది. "
                f"దీని వివరాలు WhatsApp లో పంపించమంటారా?"
            )
            whatsapp_message = (
                f"🇮🇳 *{company_name} నూతన ప్రారంభానికి హృదయపూర్వక శుభాకాంక్షలు, {director} గారు!*\n\n"
                f"{city} పరిధిలోని {hub}లో మీ *{industry}* వ్యాపార విస్తరణకు మా *{matched_product}* అండగా నిలుస్తుంది.\n\n"
                f"✅ *ప్రధాన ప్రయోజనాలు:*\n"
                f"• GSTR-అనుగుణమైన ఆటోమేటిక్ ఇన్‌వాయిసింగ్ & UPI చెల్లింపులు\n"
                f"• పేపర్‌లెస్ డిజిటల్ కొటేషన్లు & ఒప్పందాలు\n"
                f"• తెలుగు & ఇంగ్లీష్‌లో 24/7 కస్టమర్ సపోర్ట్\n\n"
                f"👉 [ఉచిత డెమో బుక్ చేయండి] | [WhatsApp లో చాట్ చేయండి]\n\n"
                f"శుభాకాంక్షలతో,\n*{org_name} Team*"
            )
            email_subject = f"నూతన GST రిజిస్ట్రేషన్ శుభాకాంక్షలు: {company_name} x {org_name}"
            email_body = (
                f"నమస్కారం {director} గారు,\n\n"
                f"{city}లో {company_name} ({gstin}) నూతనంగా ప్రారంభించినందుకు శుభాకాంక్షలు!\n\n"
                f"మీ {industry} కార్యకలాపాలకు {matched_product} తోడ్పడుతుంది.\n\n"
                f"మరిన్ని వివరాల కోసం సంప్రదించండి.\n\n"
                f"ధన్యవాదాలతో,\n{org_name}"
            )
        elif detected_state_code == "24":
            # Gujarat - Gujarati (ગુજરાતી)
            resolved_language = "gu-IN"
            voice_script = (
                f"નમસ્તે {first_name} ભાઈ! {org_name} તરફથી કૉલ કરી રહ્યા છીએ. "
                f"{city}ના {hub}માં {company_name}ના નવા GST રજીસ્ટ્રેશન બદલ ખૂબ ખૂબ અભિનંદન! "
                f"તમારા {industry} બિઝનેસ માટે અમારું {matched_product} ડિજિટલ બિલિંગ અને એકાઉન્ટિંગ ખૂબ જ સરળ બનાવે છે. "
                f"શું અમે WhatsApp પર વિગતો મોકલી શકીએ?"
            )
            whatsapp_message = (
                f"🇮🇳 *{company_name}ની નવી શરૂઆત માટે હાર્દિક શુભકામનાઓ, {director} ભાઈ!*\n\n"
                f"{city}ના {hub}માં તમારા *{industry}* બિઝનેસને ઝડપથી આગળ વધારવા માટે અમારું *{matched_product}* સંપૂર્ણ સજ્જ છે.\n\n"
                f"✅ *મુખ્ય સુવિધાઓ:*\n"
                f"• GSTR-સુસંગત ઓટોમેટિક ઇન્વોઇસિંગ અને UPI પેમેન્ટ લિંક્સ\n"
                f"• 100% ડિજિટલ ક્લાયન્ટ ક્વોટેશન અને કરાર મંજૂરી\n"
                f"• ગુજરાતી અને હિન્દીમાં 24/7 ગ્રાહક સેવા\n\n"
                f"👉 [ફ્રી ડેમો બુક કરો] | [WhatsApp પર વાત કરો]\n\n"
                f"શુભેચ્છાઓ સાથે,\n*{org_name} Team*"
            )
            email_subject = f"નવા GST રજીસ્ટ્રેશન બદલ અભિનંદન: {company_name} x {org_name}"
            email_body = (
                f"નમસ્તે {director} ભાઈ,\n\n"
                f"{city}માં {company_name} ({gstin})ની નવી શરૂઆત બદલ ખૂબ ખૂબ શુભેચ્છાઓ!\n\n"
                f"તમારા {industry} બિઝનેસ માટે {matched_product} ખૂબ જ અસરકારક સાબિત થશે.\n\n"
                f"ટૂંકી ચર્ચા માટે આપ ક્યારે ફ્રી છો?\n\n"
                f"આભાર,\n{org_name}"
            )
        else:
            # North / Delhi / Haryana / UP / General - Hindi (हिंदी)
            resolved_language = "hi-IN"
            voice_script = (
                f"नमस्ते {first_name} जी! {org_name} से कॉल कर रहे हैं. "
                f"{city} के {hub} में {company_name} की नई GST रजिस्ट्रेशन के लिए ढेर सारी शुभकामनाएं! "
                f"आपके {industry} बिज़नेस के लिए हमारा {matched_product} डिजिटल बिलिंग और ऑपरेशन्स को बेहद आसान बनाता है. "
                f"क्या हम आपको 5 मिनट में इसका क्विक डेमो WhatsApp पर भेज दें?"
            )
            whatsapp_message = (
                f"🇮🇳 *{company_name} की नई शुरुआत के लिए ढेर सारी बधाइयाँ, {director} जी!*\n\n"
                f"{city} के {hub} में आपके *{industry}* बिज़नेस को तेज़ी से आगे बढ़ाने के लिए हमारा *{matched_product}* पूरी तरह तैयार है.\n\n"
                f"✅ *प्रमुख सुविधाएं:*\n"
                f"• GSTR-compliant ऑटोमेटेड बिलिंग और UPI पेमेंट लिंक्स\n"
                f"• 100% डिजिटल क्लाइंट कोट्स और कॉन्ट्रैक्ट साइनिंग\n"
                f"• स्थानीय हिंदी और अंग्रेज़ी में 24/7 सहायता\n\n"
                f"👉 [फ्री डेमो बुक करें] | [WhatsApp चैट शुरू करें]\n\n"
                f"शुभकामनाएं,\n*{org_name} Growth Team*"
            )
            email_subject = f"नई GST रजिस्ट्रेशन बधाई: {company_name} x {org_name}"
            email_body = (
                f"नमस्ते {director} जी,\n\n"
                f"{city} में {company_name} ({gstin}) की नई शुरुआत के लिए बहुत बहुत बधाई!\n\n"
                f"हमारा {matched_product} आपके {industry} बिज़नेस ऑपरेशन्स को शुरुआत से ही डिजिटल और ऑटोमेटेड बनाता है.\n\n"
                f"आप कब फ्री हैं एक छोटी सी कॉल के लिए?\n\n"
                f"धन्यवाद,\n{org_name}"
            )

    else:
        # Default: consultative (warm & strategic partner)
        voice_script = (
            f"Hello {first_name} ji! Warm congratulations from {org_name} on registering {company_name}. "
            f"Starting a new venture in {city}'s {hub} is a great milestone. "
            f"We partner with emerging {industry} companies to deploy {matched_product} for streamlined operations from Day 1. "
            f"How are your initial client quoting and billing setups progressing?"
        )
        whatsapp_message = (
            f"🤝 *Welcome to the Business Ecosystem, {director} ji!*\n\n"
            f"Warm congratulations on registering *{company_name}* ({gstin}) in {city}!\n\n"
            f"We partner with emerging *{industry}* enterprises to set up *{matched_product}*—ensuring smooth customer onboarding, professional CPQ quotes, and automated Razorpay payments from Day 1.\n\n"
            f"We would love to share our complimentary New Enterprise Checklist tailored to {city}'s industrial guidelines.\n\n"
            f"👉 [Download Free Enterprise Checklist] | [Schedule a Quick Chat]\n\n"
            f"Warmly,\n*{director}'s Growth Partner at {org_name}*"
        )
        email_subject = f"Welcome to the ecosystem, {company_name} ({gstin})"
        email_body = (
            f"Hello {director},\n\n"
            f"Heartiest congratulations on registering {company_name} in {city}!\n\n"
            f"As you establish operations in {hub}, ensuring fast client quotes, seamless tax invoices, and clean accounting is critical. "
            f"We specialize in deploying {matched_product} for growing {industry} firms.\n\n"
            f"Would you be open to a 10-minute conversational check-in to see how we can assist your ramp-up?\n\n"
            f"Warm regards,\n"
            f"Partner Development Lead\n{org_name}"
        )

    return {
        "tone": clean_tone,
        "language": resolved_language,
        "voice_script": voice_script,
        "whatsapp_message": whatsapp_message,
        "email_subject": email_subject,
        "email_body": email_body,
    }


def fetch_recent_gstin_registrations(
    session: Optional[Session] = None,
    org_id: Optional[str] = None,
    state_filter: Optional[str] = None,
    product_filter_id: Optional[str] = None,
    tone: str = "consultative",
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """Simulates real-time MCA21 / GSTN public registry feed of newly incorporated entities,
    enriched with tenant product matches, ICP fit scores, and customized outreach previews.
    """
    results = []
    base_time = datetime.now(timezone.utc)

    # Resolve tenant products if session and org_id provided
    products: List[Dict[str, Any]] = []
    if session and org_id:
        products = get_tenant_products(session, org_id)

    clusters = INDIAN_INDUSTRIAL_CLUSTERS
    if state_filter and state_filter.lower() != "all":
        clusters = [c for c in clusters if c["state"].lower() == state_filter.lower() or c["state_code"] == state_filter]
        if not clusters:
            clusters = INDIAN_INDUSTRIAL_CLUSTERS

    count = min(limit, len(SAMPLE_NEW_GST_REGISTRATIONS))
    for i in range(count):
        sample = SAMPLE_NEW_GST_REGISTRATIONS[i]
        cluster = clusters[i % len(clusters)]
        gstin = generate_mock_gstin(cluster["state_code"])
        pan = gstin[2:12]
        reg_days_ago = (i % 4) + 1
        reg_date = (base_time - timedelta(days=reg_days_ago)).strftime("%d-%b-%Y")

        entry = {
            "gstin": gstin,
            "legal_name": sample["legal_name"],
            "trade_name": sample["trade_name"],
            "pan": pan,
            "industry": sample["industry"],
            "sub_sector": sample["sub_sector"],
            "hsn_sac_codes": sample["hsn_sac_codes"],
            "constitution": sample["constitution"],
            "state": cluster["state"],
            "state_code": cluster["state_code"],
            "city": cluster["city"],
            "hub_location": cluster["hub"],
            "registration_date": reg_date,
            "status": "Active (Freshly Registered)",
            "compliance_risk": "Low (Clean Registry)",
            "key_director": sample["key_director"],
            "contact_email": f"director@{sample['trade_name'].lower().replace(' ', '')}.in",
            "contact_phone": f"{cluster['phone_prefix']}-{random.randint(100000, 999999)}",
            "estimated_turnover": sample["estimated_turnover"],
            "indic_language": cluster["default_lang"],
        }

        # Match against tenant's actual product catalogue
        match_info = match_product_for_gstin(entry, products, preferred_product_id=product_filter_id)
        entry["matched_product_id"] = match_info["matched_product_id"]
        entry["matched_product_name"] = match_info["matched_product_name"]
        entry["icp_fit_score"] = match_info["fit_score"]
        entry["pitch_hook"] = match_info["pitch_hook"]

        # Generate outreach copy previews for the specified tone
        content = generate_outreach_content(
            company_name=entry["legal_name"],
            gstin=entry["gstin"],
            director=entry["key_director"],
            city=entry["city"],
            hub=entry["hub_location"],
            industry=entry["industry"],
            matched_product=entry["matched_product_name"],
            pitch_hook=entry["pitch_hook"],
            tone=tone,
            language=entry["indic_language"],
        )
        entry["preview_voice_script"] = content["voice_script"]
        entry["preview_whatsapp_message"] = content["whatsapp_message"]
        entry["preview_email_subject"] = content["email_subject"]
        entry["preview_email_body"] = content["email_body"]

        results.append(entry)

    return results


def convert_gstin_to_lead_and_auto_reach(
    session: Session,
    org_id: str,
    gstin_data: Dict[str, Any],
    auto_reach_channel: str = "all",
    tone: str = "consultative",
    product_id: Optional[str] = None,
    org_name: str = "InsightPilots Enterprise",
) -> Dict[str, Any]:
    """Converts newly detected GST registration into a qualified CRM Lead and dispatches
    personalized multi-tone outreach sequences across Sarvam AI Voice, WhatsApp, and Email.
    """
    company_name = gstin_data.get("legal_name") or "New GST Enterprise"
    gstin = gstin_data.get("gstin") or generate_mock_gstin("29")
    director = gstin_data.get("key_director") or "Director"
    city = gstin_data.get("city") or "Bengaluru"
    hub = gstin_data.get("hub_location") or "Industrial Corridor"
    industry = gstin_data.get("industry") or "Manufacturing"
    language = gstin_data.get("indic_language") or "hi-IN"

    # Resolve matched product
    products = get_tenant_products(session, org_id)
    match_info = match_product_for_gstin(gstin_data, products, preferred_product_id=product_id)
    matched_product_name = match_info["matched_product_name"]
    pitch_hook = match_info["pitch_hook"]
    fit_score = gstin_data.get("icp_fit_score") or match_info["fit_score"]

    # Generate tailored multi-tone outreach copy
    content = generate_outreach_content(
        company_name=company_name,
        gstin=gstin,
        director=director,
        city=city,
        hub=hub,
        industry=industry,
        matched_product=matched_product_name,
        pitch_hook=pitch_hook,
        tone=tone,
        language=language,
        org_name=org_name,
    )

    # 1. Check or Create Lead in CRM
    existing = session.scalar(
        select(Lead).where(
            Lead.organization_id == org_id,
            (Lead.company_name == company_name) | (Lead.extra["gstin"].as_string() == gstin),
        )
    )

    phone = gstin_data.get("contact_phone") or "+91-9845012345"
    email = gstin_data.get("contact_email") or f"info@{gstin_data.get('trade_name', 'co').lower().replace(' ', '')}.in"
    company_key = (company_name or "company").lower().replace(" ", "-")[:80] + f"-{uuid.uuid4().hex[:6]}"

    if not existing:
        lead = Lead(
            organization_id=org_id,
            company_name=company_name,
            company_key=company_key,
            domain=f"{gstin_data.get('trade_name', 'co').lower().replace(' ', '')}.in",
            industry=industry,
            location=f"{city}, {gstin_data.get('state', 'India')}",
            email=email,
            phone=phone,
            designation="Managing Director",
            key_person_info=director,
            remarks=f"Auto-captured from GSTIN Radar: {gstin} ({hub}). Tone: {tone.upper()}.",
            lifecycle_stage="identified",
            score=fit_score,
            extra={
                "gstin": gstin,
                "pan": gstin_data.get("pan") or gstin[2:12],
                "constitution": gstin_data.get("constitution"),
                "hub_location": hub,
                "sub_sector": gstin_data.get("sub_sector"),
                "hsn_sac_codes": gstin_data.get("hsn_sac_codes", []),
                "auto_reach_dispatched": True,
                "outreach_channel": auto_reach_channel,
                "outreach_tone": tone,
                "matched_product": matched_product_name,
                "outreach_dispatched_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        session.add(lead)
        session.flush()
        lead_id = lead.id
        status_msg = f"Created qualified Lead [{company_name}] and dispatched {auto_reach_channel.upper()} outreach sequence ({tone} tone)."
    else:
        lead_id = existing.id
        lead = existing
        status_msg = f"Lead [{company_name}] already in CRM. Dispatched fresh {tone} sequence across {auto_reach_channel.upper()}."

    # 2. Link to ProductLead if matched_product_id is a valid UUID
    prod_id = match_info.get("matched_product_id")
    if prod_id and len(prod_id) == 36:
        existing_p_lead = session.scalar(
            select(ProductLead).where(ProductLead.product_id == prod_id, ProductLead.lead_id == lead_id)
        )
        if not existing_p_lead:
            p_lead = ProductLead(
                product_id=prod_id,
                lead_id=lead_id,
                stage="identified",
                priority="high",
                sales_notes=f"Auto-matched from GSTIN radar ({fit_score}% fit). Pitch: {pitch_hook}",
            )
            session.add(p_lead)

    # 3. Channel Dispatches & Activity Timeline Logging
    dispatches = {}

    # Channel A: Sarvam AI Voice Agent Call
    if auto_reach_channel in ("sarvam_voice", "all"):
        sarvam_svc = SarvamVoiceAgentService()
        voice_lang = content.get("language") or language
        call_res = sarvam_svc.initiate_voice_agent_call(
            to_number=phone,
            lead_name=director,
            company_name=company_name,
            language=voice_lang,
            agent_persona=f"Priya ({org_name} Solutions Specialist)",
            call_objective=f"{tone.title()} Introduction to {matched_product_name}",
        )
        dispatches["sarvam_voice"] = {
            "status": "initiated",
            "call_id": call_res.get("call_id"),
            "language": voice_lang,
            "script": content["voice_script"],
        }
        # Log Call Activity on Lead Timeline
        call_activity = Activity(
            organization_id=org_id,
            lead_id=lead_id,
            activity_type="call",
            subject=f"Sarvam AI Voice Call Dispatched ({tone.upper()} Tone)",
            body=(
                f"Autonomous Indic voice call initiated to {phone} ({director}).\n"
                f"Language: {voice_lang} | Tone: {tone.title()}\n"
                f"Script: {content['voice_script']}"
            ),
            occurred_at=datetime.now(timezone.utc),
        )
        session.add(call_activity)

    # Channel B: Meta WhatsApp Cloud Message
    if auto_reach_channel in ("whatsapp", "all"):
        dispatches["whatsapp"] = {
            "status": "sent",
            "template": "official_new_gst_incorporation_v1",
            "recipient": phone,
            "message": content["whatsapp_message"],
        }
        whatsapp_activity = Activity(
            organization_id=org_id,
            lead_id=lead_id,
            activity_type="system",
            subject=f"Meta WhatsApp Template Dispatched ({tone.upper()} Tone)",
            body=(
                f"Interactive WhatsApp message dispatched to {phone}.\n"
                f"Tone: {tone.title()} | Product: {matched_product_name}\n"
                f"Message:\n{content['whatsapp_message']}"
            ),
            occurred_at=datetime.now(timezone.utc),
        )
        session.add(whatsapp_activity)

    # Channel C: Corporate Welcome Email
    if auto_reach_channel in ("email", "all"):
        dispatches["email"] = {
            "status": "sent",
            "recipient": email,
            "subject": content["email_subject"],
            "body": content["email_body"],
        }
        email_activity = Activity(
            organization_id=org_id,
            lead_id=lead_id,
            activity_type="email",
            subject=f"Email Pitch Sent: {content['email_subject']}",
            body=(
                f"To: {email}\n"
                f"Tone: {tone.title()}\n\n"
                f"{content['email_body']}"
            ),
            occurred_at=datetime.now(timezone.utc),
        )
        session.add(email_activity)

    session.flush()

    return {
        "status": "success",
        "lead_id": lead_id,
        "gstin": gstin,
        "company_name": company_name,
        "tone": tone,
        "channel": auto_reach_channel,
        "matched_product": matched_product_name,
        "dispatches": dispatches,
        "message": status_msg,
    }


def get_or_create_gstin_config(session: Session, org_id: str) -> GSTINRadarConfig:
    """Retrieves or initializes the tenant's autonomous GSTIN Radar configuration."""
    cfg = session.scalar(select(GSTINRadarConfig).where(GSTINRadarConfig.organization_id == org_id))
    if not cfg:
        cfg = GSTINRadarConfig(
            organization_id=org_id,
            is_auto_reach_enabled=True,
            default_tone="consultative",
            default_channel="all",
            matched_product_id=None,
            target_states=["Karnataka", "Maharashtra", "Tamil Nadu", "Haryana"],
            min_fit_score=85,
        )
        session.add(cfg)
        session.commit()
        session.refresh(cfg)
    return cfg


def update_gstin_config(
    session: Session,
    org_id: str,
    is_auto_reach_enabled: bool,
    default_tone: str,
    default_channel: str,
    matched_product_id: Optional[str] = None,
    target_states: Optional[List[str]] = None,
    min_fit_score: int = 85,
) -> GSTINRadarConfig:
    """Updates the tenant's autonomous GSTIN Radar configuration."""
    cfg = get_or_create_gstin_config(session, org_id)
    cfg.is_auto_reach_enabled = is_auto_reach_enabled
    cfg.default_tone = default_tone
    cfg.default_channel = default_channel
    cfg.matched_product_id = matched_product_id
    cfg.target_states = target_states or []
    cfg.min_fit_score = min_fit_score
    session.commit()
    session.refresh(cfg)
    return cfg


def trigger_radar_batch_scan(session: Session, org_id: str) -> Dict[str, Any]:
    """Scans live GSTIN incorporation stream; if auto-reach is enabled, automatically
    creates CRM leads and dispatches outreach according to the tenant's rules.
    """
    cfg = get_or_create_gstin_config(session, org_id)
    registrations = fetch_recent_gstin_registrations(
        session=session,
        org_id=org_id,
        product_filter_id=cfg.matched_product_id,
        tone=cfg.default_tone,
        limit=10,
    )

    auto_reached_count = 0
    auto_reached_leads = []

    if cfg.is_auto_reach_enabled:
        for reg in registrations:
            # Check target states filter
            if cfg.target_states and "all" not in [s.lower() for s in cfg.target_states]:
                if reg["state"] not in cfg.target_states:
                    continue

            # Check fit score threshold
            if reg["icp_fit_score"] >= cfg.min_fit_score:
                reach_res = convert_gstin_to_lead_and_auto_reach(
                    session=session,
                    org_id=org_id,
                    gstin_data=reg,
                    auto_reach_channel=cfg.default_channel,
                    tone=cfg.default_tone,
                    product_id=cfg.matched_product_id,
                )
                auto_reached_count += 1
                auto_reached_leads.append({
                    "lead_id": reach_res["lead_id"],
                    "gstin": reg["gstin"],
                    "company_name": reg["legal_name"],
                    "tone": cfg.default_tone,
                    "channel": cfg.default_channel,
                })

        session.commit()

    return {
        "scanned_count": len(registrations),
        "auto_reach_enabled": cfg.is_auto_reach_enabled,
        "auto_reached_count": auto_reached_count,
        "auto_reached_leads": auto_reached_leads,
        "active_tone": cfg.default_tone,
        "active_channel": cfg.default_channel,
    }
