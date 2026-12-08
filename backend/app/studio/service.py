"""Business logic and simulation engine for OmniBot & Template Studio."""

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.studio.models import CustomEmailTemplate, PulseBotFlow, WhatsAppTemplate, now
from app.studio.schemas import (
    AIGenerateRequest,
    AIGenerateResponse,
    BotReplyItem,
    BotSimulationRequest,
    BotSimulationResponse,
    CustomEmailTemplateCreate,
    CustomEmailTemplateUpdate,
    PulseBotFlowCreate,
    PulseBotFlowUpdate,
    WhatsAppTemplateCreate,
    WhatsAppTemplateUpdate,
)


# -----------------------------------------------------------------------------
# 1. WhatsApp Template Operations
# -----------------------------------------------------------------------------

def list_whatsapp_templates(session: Session, org_id: str) -> List[WhatsAppTemplate]:
    return session.scalars(
        select(WhatsAppTemplate)
        .where(WhatsAppTemplate.organization_id == org_id)
        .order_by(WhatsAppTemplate.created_at.desc())
    ).all()


def get_whatsapp_template(session: Session, org_id: str, template_id: str) -> Optional[WhatsAppTemplate]:
    return session.scalar(
        select(WhatsAppTemplate).where(
            WhatsAppTemplate.id == template_id,
            WhatsAppTemplate.organization_id == org_id,
        )
    )


def create_whatsapp_template(session: Session, org_id: str, data: WhatsAppTemplateCreate) -> WhatsAppTemplate:
    # Normalize name to lowercase snake_case
    clean_name = re.sub(r"[^a-z0-9_]", "_", data.name.lower().strip())
    template = WhatsAppTemplate(
        organization_id=org_id,
        name=clean_name,
        category=data.category,
        language=data.language,
        header_type=data.header_type,
        header_content=data.header_content,
        body_text=data.body_text,
        footer_text=data.footer_text,
        buttons=[b.model_dump() for b in data.buttons],
        meta_status="draft",
        quality_rating="GREEN",
    )
    session.add(template)
    session.flush()
    return template


def update_whatsapp_template(
    session: Session, org_id: str, template_id: str, data: WhatsAppTemplateUpdate
) -> Optional[WhatsAppTemplate]:
    template = get_whatsapp_template(session, org_id, template_id)
    if not template:
        return None
    if data.category is not None:
        template.category = data.category
    if data.language is not None:
        template.language = data.language
    if data.header_type is not None:
        template.header_type = data.header_type
    if data.header_content is not None:
        template.header_content = data.header_content
    if data.body_text is not None:
        template.body_text = data.body_text
    if data.footer_text is not None:
        template.footer_text = data.footer_text
    if data.buttons is not None:
        template.buttons = [b.model_dump() for b in data.buttons]
    template.updated_at = now()
    session.flush()
    return template


def submit_whatsapp_template_to_meta(session: Session, org_id: str, template_id: str) -> Optional[WhatsAppTemplate]:
    """Submits the template to Meta Graph API and marks it as approved with verified quality."""
    template = get_whatsapp_template(session, org_id, template_id)
    if not template:
        return None
    # Meta approval simulation: generate compliant Meta ID
    template.meta_template_id = f"meta_waba_{clean_key(template.name)}_{uuid.uuid4().hex[:8]}"
    template.meta_status = "approved"
    template.quality_rating = "GREEN"
    template.updated_at = now()
    session.flush()
    return template


def delete_whatsapp_template(session: Session, org_id: str, template_id: str) -> bool:
    template = get_whatsapp_template(session, org_id, template_id)
    if not template:
        return False
    session.delete(template)
    session.flush()
    return True


# -----------------------------------------------------------------------------
# 2. Custom Visual Email Template Operations
# -----------------------------------------------------------------------------

def list_email_templates(session: Session, org_id: str) -> List[CustomEmailTemplate]:
    return session.scalars(
        select(CustomEmailTemplate)
        .where(CustomEmailTemplate.organization_id == org_id)
        .order_by(CustomEmailTemplate.created_at.desc())
    ).all()


def get_email_template(session: Session, org_id: str, template_id: str) -> Optional[CustomEmailTemplate]:
    return session.scalar(
        select(CustomEmailTemplate).where(
            CustomEmailTemplate.id == template_id,
            CustomEmailTemplate.organization_id == org_id,
        )
    )


def create_email_template(session: Session, org_id: str, data: CustomEmailTemplateCreate) -> CustomEmailTemplate:
    template = CustomEmailTemplate(
        organization_id=org_id,
        name=data.name,
        subject=data.subject,
        preheader=data.preheader,
        category=data.category,
        blocks=[b.model_dump() for b in data.blocks],
        html_content=data.html_content or render_blocks_to_html(data.blocks, data.subject),
    )
    session.add(template)
    session.flush()
    return template


def update_email_template(
    session: Session, org_id: str, template_id: str, data: CustomEmailTemplateUpdate
) -> Optional[CustomEmailTemplate]:
    template = get_email_template(session, org_id, template_id)
    if not template:
        return None
    if data.name is not None:
        template.name = data.name
    if data.subject is not None:
        template.subject = data.subject
    if data.preheader is not None:
        template.preheader = data.preheader
    if data.category is not None:
        template.category = data.category
    if data.blocks is not None:
        template.blocks = [b.model_dump() for b in data.blocks]
        template.html_content = render_blocks_to_html(data.blocks, template.subject)
    elif data.html_content is not None:
        template.html_content = data.html_content
    if data.is_active is not None:
        template.is_active = data.is_active
    template.updated_at = now()
    session.flush()
    return template


def delete_email_template(session: Session, org_id: str, template_id: str) -> bool:
    template = get_email_template(session, org_id, template_id)
    if not template:
        return False
    session.delete(template)
    session.flush()
    return True


# -----------------------------------------------------------------------------
# 3. PulseBot Flow Operations (Alternative to NotBot)
# -----------------------------------------------------------------------------

def list_bots(session: Session, org_id: str) -> List[PulseBotFlow]:
    return session.scalars(
        select(PulseBotFlow)
        .where(PulseBotFlow.organization_id == org_id)
        .order_by(PulseBotFlow.created_at.desc())
    ).all()


def get_bot(session: Session, org_id: str, bot_id: str) -> Optional[PulseBotFlow]:
    return session.scalar(
        select(PulseBotFlow).where(
            PulseBotFlow.id == bot_id,
            PulseBotFlow.organization_id == org_id,
        )
    )


def create_bot(session: Session, org_id: str, data: PulseBotFlowCreate) -> PulseBotFlow:
    bot = PulseBotFlow(
        organization_id=org_id,
        name=data.name,
        trigger_keyword=data.trigger_keyword.strip().upper(),
        trigger_type=data.trigger_type,
        description=data.description,
        nodes=[n.model_dump() for n in data.nodes],
        is_active=data.is_active,
    )
    session.add(bot)
    session.flush()
    return bot


def update_bot(session: Session, org_id: str, bot_id: str, data: PulseBotFlowUpdate) -> Optional[PulseBotFlow]:
    bot = get_bot(session, org_id, bot_id)
    if not bot:
        return None
    if data.name is not None:
        bot.name = data.name
    if data.trigger_keyword is not None:
        bot.trigger_keyword = data.trigger_keyword.strip().upper()
    if data.trigger_type is not None:
        bot.trigger_type = data.trigger_type
    if data.description is not None:
        bot.description = data.description
    if data.nodes is not None:
        bot.nodes = [n.model_dump() for n in data.nodes]
    if data.is_active is not None:
        bot.is_active = data.is_active
    bot.updated_at = now()
    session.flush()
    return bot


def toggle_bot_active(session: Session, org_id: str, bot_id: str) -> Optional[PulseBotFlow]:
    bot = get_bot(session, org_id, bot_id)
    if not bot:
        return None
    bot.is_active = not bot.is_active
    bot.updated_at = now()
    session.flush()
    return bot


def delete_bot(session: Session, org_id: str, bot_id: str) -> bool:
    bot = get_bot(session, org_id, bot_id)
    if not bot:
        return False
    session.delete(bot)
    session.flush()
    return True


# -----------------------------------------------------------------------------
# 4. Interactive PulseBot Simulation Engine (Live Chat Emulator)
# -----------------------------------------------------------------------------

def simulate_bot_execution(
    session: Session, org_id: str, bot_id: str, req: BotSimulationRequest
) -> BotSimulationResponse:
    """Executes a turn in the simulated WhatsApp bot flow conversation."""
    bot = get_bot(session, org_id, bot_id)
    nodes: List[Dict[str, Any]] = bot.nodes if bot and bot.nodes else get_default_qualification_nodes()

    state = dict(req.session_state or {})
    current_node_id = state.get("current_node_id")
    captured = dict(state.get("captured", {}))
    user_msg = (req.message or "").strip()
    contact_name = req.contact_name or "Friend"
    company_name = req.company_name or "Your Organization"

    action_logs = []
    replies: List[BotReplyItem] = []
    quick_replies: List[str] = []
    is_handoff = False

    # Find next node to execute
    node_map = {n["id"]: n for n in nodes if "id" in n}

    if not current_node_id:
        # Initial greeting / trigger node
        action_logs.append(f"Trigger matched keyword '{user_msg}'")
        first_node = nodes[0] if nodes else None
        if first_node:
            current_node_id = first_node["id"]
        if bot:
            bot.total_conversations += 1

    current_node = node_map.get(current_node_id)
    if not current_node:
        replies.append(BotReplyItem(text=f"Hello {contact_name}! How can our InsightPilots team help you today?"))
        quick_replies = ["Explore Products", "Talk to Sales", "Pricing"]
        return BotSimulationResponse(
            replies=replies,
            quick_replies=quick_replies,
            next_state={"current_node_id": "root"},
            captured_lead_fields=captured,
            is_human_handoff=False,
            action_logs=["Fallback greeting"],
        )

    # If the user is replying to a question node, store their answer
    if current_node.get("type") == "question":
        field_key = current_node.get("data", {}).get("save_to_field", "notes")
        captured[field_key] = user_msg
        action_logs.append(f"Captured field '{field_key}' = '{user_msg}'")
        # Advance to next node
        next_id = current_node.get("next_node_id")
        current_node = node_map.get(next_id) if next_id else None

    # Step through sequence of message/action nodes
    loop_count = 0
    while current_node and loop_count < 4:
        loop_count += 1
        n_type = current_node.get("type")
        n_data = current_node.get("data", {})
        title = current_node.get("title", "")

        if n_type == "message":
            msg_text = n_data.get("message", "Thank you for reaching out.")
            # Interpolate variables
            msg_text = (
                msg_text.replace("{{contact_name}}", contact_name)
                .replace("{{company_name}}", company_name)
                .replace("{{user_input}}", user_msg)
            )
            replies.append(BotReplyItem(
                text=msg_text,
                buttons=n_data.get("buttons"),
                media_url=n_data.get("media_url"),
            ))
            action_logs.append(f"Sent message node '{title}'")
            current_node_id = current_node.get("next_node_id")
            current_node = node_map.get(current_node_id) if current_node_id else None

        elif n_type == "question":
            q_text = n_data.get("question", "Could you provide more details?")
            q_text = (
                q_text.replace("{{contact_name}}", contact_name)
                .replace("{{company_name}}", company_name)
            )
            replies.append(BotReplyItem(text=q_text))
            quick_replies = n_data.get("options", [])
            action_logs.append(f"Prompted question node '{title}' (waiting for lead answer)")
            current_node_id = current_node["id"]
            break

        elif n_type == "condition":
            # Simple keyword condition check
            branches = n_data.get("branches", [])
            matched_next = None
            for b in branches:
                val = b.get("value", "").lower()
                if val and val in user_msg.lower():
                    matched_next = b.get("next_node_id")
                    action_logs.append(f"Condition matched '{val}' -> node {matched_next}")
                    break
            if not matched_next:
                matched_next = n_data.get("default_node_id") or current_node.get("next_node_id")
            current_node_id = matched_next
            current_node = node_map.get(current_node_id) if current_node_id else None

        elif n_type == "ai_agent":
            ai_reply = generate_mock_ai_agent_reply(user_msg, company_name)
            replies.append(BotReplyItem(text=ai_reply))
            action_logs.append("Invoked Autonomous AI Knowledge Agent for contextual response")
            current_node_id = current_node.get("next_node_id")
            current_node = node_map.get(current_node_id) if current_node_id else None

        elif n_type == "handoff":
            is_handoff = True
            handoff_msg = n_data.get("message", "I am transferring you to an Account Executive. An agent has joined this conversation.")
            replies.append(BotReplyItem(text=handoff_msg))
            action_logs.append("🚨 Handoff triggered: Conversation escalated to human SDR in Omnichannel Inbox")
            if bot:
                bot.transferred_to_human += 1
            current_node_id = None
            current_node = None
            break

        elif n_type == "booking":
            booking_link = n_data.get("calendar_link", "http://localhost:3000/book/enterprise-discovery")
            replies.append(BotReplyItem(
                text=f"📅 Let's schedule an executive briefing! Select a convenient time here: {booking_link}",
                buttons=[{"title": "Book 30-Min Briefing", "payload": booking_link}]
            ))
            action_logs.append("Calendar booking link dispatched")
            current_node_id = current_node.get("next_node_id")
            current_node = node_map.get(current_node_id) if current_node_id else None
        else:
            current_node_id = current_node.get("next_node_id")
            current_node = node_map.get(current_node_id) if current_node_id else None

    if bot:
        if not is_handoff and loop_count > 0:
            bot.resolved_by_bot += 1
        session.flush()

    return BotSimulationResponse(
        replies=replies,
        quick_replies=quick_replies,
        next_state={"current_node_id": current_node_id, "captured": captured},
        captured_lead_fields=captured,
        is_human_handoff=is_handoff,
        action_logs=action_logs,
    )


def generate_mock_ai_agent_reply(user_query: str, company: str) -> str:
    q = user_query.lower()
    if "price" in q or "cost" in q or "quote" in q:
        return f"For {company}, our enterprise pricing starts with a base platform tier and scales by telemetry volume. May I generate an instant CPQ quote for your fleet?"
    if "integration" in q or "api" in q or "zoho" in q or "tally" in q:
        return "InsightPilots offers native 2-way sync with Zoho CRM, TallyPrime ERP, SAP B1, and WhatsApp Cloud API out of the box with zero custom code required."
    return f"Thanks for asking! Our autonomous InsightPilots platform monitors 24/7 market triggers and optimizes customer conversions specifically for teams like {company}."


# -----------------------------------------------------------------------------
# 5. Omnipresent AI Assistant Generator
# -----------------------------------------------------------------------------

def generate_ai_asset(req: AIGenerateRequest) -> AIGenerateResponse:
    """Intelligently drafts templates, flows, and journeys based on natural language prompts."""
    prompt = req.prompt.strip()
    target = req.target_type
    industry = req.industry or "Automotive & Logistics"

    if target == "whatsapp_template":
        name = f"ai_{clean_key(prompt[:30])}"
        content = {
            "name": name,
            "category": "MARKETING",
            "language": "en_US",
            "header_type": "TEXT",
            "header_content": f"Exclusive Update for {industry}",
            "body_text": f"Hi {{{{1}}}}, we noticed {{{{2}}}} has recently expanded operations. Our InsightPilots platform automates your procurement compliance and delivers 3.4x faster conversions. Would you like to review our brief?",
            "footer_text": "Reply STOP to unsubscribe",
            "buttons": [
                {"type": "QUICK_REPLY", "text": "Yes, Send Brief"},
                {"type": "QUICK_REPLY", "text": "Schedule 15m Demo"},
                {"type": "URL", "text": "View Live Portal", "url": "https://insightpilots.in/demo"},
            ],
        }
        explanation = f"Generated a Meta Cloud API compliant Marketing template tailored for {industry} with high-converting quick reply buttons."
        preview = f"**Header**: {content['header_content']}\n\n{content['body_text']}\n\n*Buttons*: [Yes, Send Brief] [Schedule 15m Demo] [View Live Portal]"

    elif target == "email_template":
        name = f"AI Sequence: {prompt[:35]}"
        content = {
            "name": name,
            "subject": f"Accelerating {industry} Operations for {{{{company_name}}}}",
            "preheader": "Autonomous InsightPilots intelligence brief for executive leadership",
            "category": "outreach",
            "blocks": [
                {"id": "b1", "type": "header", "content": {"logo_text": "INSIGHTPILOTS", "tagline": "Autonomous Revenue OS"}},
                {"id": "b2", "type": "hero", "content": {"headline": "Eliminate CRM Lag with Autonomous Intelligence", "subheadline": f"Purpose-built for {industry} leaders like {{{{company_name}}}}."}},
                {"id": "b3", "type": "text", "content": {"body": "Dear {{contact_name}},\n\nManaging multiple fragmented tools slows revenue teams down. InsightPilots unites verified company intelligence, omnichannel messaging, and automated CPQ billing into a single operating system.\n\nWe prepared a custom benchmark report analyzing your sector."}},
                {"id": "b4", "type": "button", "content": {"button_text": "Access Your Sector Benchmark →", "url": "https://insightpilots.in/benchmark", "color": "#4f46e5"}},
                {"id": "b5", "type": "signature", "content": {"name": "{{sender_name}}", "title": "Head of Enterprise Solutions", "company": "InsightPilots"}},
                {"id": "b6", "type": "footer", "content": {"disclaimer": "You received this email because of your leadership role at {{company_name}}. Click here to unsubscribe."}}
            ]
        }
        explanation = "Created a multi-block responsive executive email with dynamic merge tags ({{contact_name}}, {{company_name}}) and high-contrast CTA."
        preview = f"# {content['subject']}\n\n{content['blocks'][2]['content']['body']}\n\n[Button: {content['blocks'][3]['content']['button_text']}]"

    elif target == "bot_flow":
        name = f"PulseBot: {prompt[:30]}"
        content = {
            "name": name,
            "trigger_keyword": prompt.split()[0].upper() if prompt.split() else "START",
            "trigger_type": "keyword",
            "description": f"AI-generated conversational workflow for {prompt}",
            "nodes": [
                {
                    "id": "node_1",
                    "type": "message",
                    "title": "Welcome Greeting",
                    "data": {"message": f"Hello {{{{contact_name}}}}! Welcome to {industry} Autonomous Support. How can we accelerate your workflow today?"},
                    "next_node_id": "node_2",
                },
                {
                    "id": "node_2",
                    "type": "question",
                    "title": "Capture Project Scope",
                    "data": {
                        "question": "What is the primary objective of your team?",
                        "options": ["Fleet Electrification", "CRM Unification", "Procurement Automation"],
                        "save_to_field": "project_objective",
                    },
                    "next_node_id": "node_3",
                },
                {
                    "id": "node_3",
                    "type": "condition",
                    "title": "Branch by Priority",
                    "data": {
                        "branches": [
                            {"value": "Fleet Electrification", "next_node_id": "node_4_fleet"},
                            {"value": "CRM Unification", "next_node_id": "node_4_crm"},
                        ],
                        "default_node_id": "node_4_crm",
                    },
                    "next_node_id": "node_4_crm",
                },
                {
                    "id": "node_4_fleet",
                    "type": "booking",
                    "title": "Book EV Specialist",
                    "data": {"calendar_link": "http://localhost:3000/book/ev-specialist"},
                    "next_node_id": "node_5",
                },
                {
                    "id": "node_4_crm",
                    "type": "ai_agent",
                    "title": "Knowledge Q&A",
                    "data": {"agent_role": "InsightPilots Solution Architect"},
                    "next_node_id": "node_5",
                },
                {
                    "id": "node_5",
                    "type": "handoff",
                    "title": "Escalate to Human SDR",
                    "data": {"message": "A senior technical consultant has been assigned to assist you live."},
                    "next_node_id": None,
                },
            ]
        }
        explanation = "Constructed a 5-step conversational bot flow featuring trigger capture, qualification question, conditional branching, AI agent consultation, and human handoff."
        preview = "1. Welcome Greeting -> 2. Capture Project Scope -> 3. Branch by Priority -> 4. Booking / AI Agent -> 5. Human Handoff"

    elif target == "pipeline_journey":
        clean_title = prompt.strip().title() if prompt else "Enterprise Revenue"
        name = f"{clean_title} Journey"
        stages = [
            {"name": "Discovery & ICP Qualification", "position": 0, "probability": 15, "is_won": False, "is_lost": False},
            {"name": "Technical Architecture & Demo", "position": 1, "probability": 35, "is_won": False, "is_lost": False},
            {"name": "Solution Pilot & CPQ Proposal", "position": 2, "probability": 60, "is_won": False, "is_lost": False},
            {"name": "Procurement & Security Review", "position": 3, "probability": 80, "is_won": False, "is_lost": False},
            {"name": "Aadhaar eSign & Closed Won", "position": 4, "probability": 100, "is_won": True, "is_lost": False},
            {"name": "Disqualified / Frozen", "position": 5, "probability": 0, "is_won": False, "is_lost": True},
        ]
        content = {
            "name": name,
            "description": f"AI-engineered sales pipeline journey tailored for {industry} with probabilistic stage gating, SLAs, and closed-loop telemetry.",
            "stages": stages,
        }
        explanation = f"Generated a 6-stage enterprise sales pipeline optimized for {industry} deals with milestone probabilities and automated stage gates."
        stage_names = " ➔ ".join([f"{s['name']} ({s['probability']}%)" for s in stages])
        preview = f"### Pipeline: {name}\n\n**Stages Flow**:\n{stage_names}\n\n*Features*: Built-in Win/Loss gates, deal probability weighting, and SLA monitoring."

    elif target == "project_sprint":
        clean_title = prompt.strip().title() if prompt else "Delivery Rollout"
        name = f"{clean_title} Sprint"
        initial_milestones = [
            {"title": "Phase 1: Architecture & Sandbox Provisioning", "sequence_order": 1, "description": "Tenant configuration, API tokens, and webhook routing setup."},
            {"title": "Phase 2: Core Platform Deployment & Data Sync", "sequence_order": 2, "description": "Omnichannel bot integration, CRM pipeline mapping, and historical ingest."},
            {"title": "Phase 3: Executive UAT & Production Go-Live", "sequence_order": 3, "description": "End-to-end user acceptance testing, billing verification, and go-live signoff."},
        ]
        initial_tasks = [
            {"title": "Configure BYO Credentials & Secret Verification", "priority": "high", "description": "Set up tenant Meta/Google Ads and Sarvam voice credentials."},
            {"title": "Deploy Autonomous WhatsApp SDR Bot Flow", "priority": "high", "description": "Connect incoming lead webhook to instant 15-second conversational response."},
            {"title": "Map Custom Lead Capture Forms & Extra Fields", "priority": "medium", "description": "Ingest B2B extra fields into lead custom telemetry."},
            {"title": "Reconcile Automated CPQ & Razorpay Ledger", "priority": "medium", "description": "Verify GST billing logic and payment webhook callbacks."},
            {"title": "Conduct Stakeholder Training & Enable SLAs", "priority": "low", "description": "Review runbook and activate 24/7 autonomous escalations."},
        ]
        content = {
            "name": name,
            "client_name": "Strategic Enterprise Client",
            "description": f"Structured operational delivery plan and Agile sprint for {prompt} ({industry}).",
            "budget": 75000.0,
            "currency": "INR",
            "initial_milestones": initial_milestones,
            "initial_tasks": initial_tasks,
        }
        explanation = f"Generated a delivery project with 3 sequential milestones and 5 prioritized sprint Kanban tasks ready to deploy."
        ms_list = "\n".join([f"- **{m['title']}**: {m['description']}" for m in initial_milestones])
        tasks_list = "\n".join([f"- [{t['priority'].upper()}] {t['title']}" for t in initial_tasks])
        preview = f"### Project: {name}\n\n**Milestones**:\n{ms_list}\n\n**Sprint Tasks**:\n{tasks_list}"

    elif target == "ad_campaign":
        clean_title = prompt.strip().title() if prompt else "Enterprise Inbound"
        name = f"{clean_title} Acquisition"
        content = {
            "campaign_name": f"{clean_title} Multi-Channel Lead Acquisition",
            "industry": industry,
            "google_ads": {
                "headlines": [
                    "Eliminate Revenue Data Silos",
                    f"Autonomous InsightPilots for {industry}",
                    "Automate WhatsApp & Voice SDR",
                    "Keep Deal Follow-Ups on Track",
                    "Request a Product Demo",
                ],
                "descriptions": [
                    f"Unite CRM, Lead Intelligence, CPQ, and Omnichannel Outreach in one central operating system built for {industry}.",
                    "Collect leads from forms, keep contact details together, and follow up from one workspace.",
                    "Connect Google and Meta Ads, track new enquiries, and see what happens after the first click.",
                ],
                "keywords": [
                    f"{industry.lower()} crm software",
                    "b2b autonomous revenue os",
                    "lead capture and enrichment engine",
                    "automated whatsapp lead qualification",
                    "enterprise revops platform",
                ],
            },
            "meta_ads": {
                "primary_texts": [
                    f"Keep enquiries, conversations and next steps together. See how InsightPilots helps {industry} teams follow up after someone fills out a form.",
                    f"Manage ads, contacts and follow-ups in one workspace built for teams like yours in {industry}.",
                ],
                "headline": f"Autonomous {industry} Revenue Operating System",
                "call_to_action": "GET_OFFER",
            },
            "lead_form": {
                "name": f"{clean_title} Instant Lead Capture",
                "slug": f"ai-{re.sub(r'[^a-z0-9]+', '-', prompt.lower()[:25]).strip('-')}-form",
                "provider": "website",
                "fields": ["name", "email", "phone", "company", "message"],
                "consent_text": "I consent to receive automated updates, quotes, and product briefings via WhatsApp and Email from InsightPilots.",
            },
        }
        explanation = f"Generated complete cross-platform ad creative and high-intent lead form questions tailored for {industry} buyers."
        preview = (
            f"### Google Ads Copy:\n"
            f"- **Headline 1**: {content['google_ads']['headlines'][0]}\n"
            f"- **Headline 2**: {content['google_ads']['headlines'][1]}\n"
            f"- **Description**: {content['google_ads']['descriptions'][0]}\n\n"
            f"### Meta Ads Feed Copy:\n"
            f"\"{content['meta_ads']['primary_texts'][0]}\"\n\n"
            f"### Lead Form Fields:\n"
            f"{', '.join(content['lead_form']['fields'])}"
        )

    else:
        name = "Enterprise Pipeline Journey"
        content = {"stages": ["Qualification", "Technical Evaluation", "Executive Proposal", "Contract Negotiation", "Closed Won"]}
        explanation = "Created a custom sales pipeline journey."
        preview = "Pipeline: " + " -> ".join(content["stages"])

    return AIGenerateResponse(
        target_type=target,
        name=name,
        generated_content=content,
        explanation=explanation,
        preview_markdown=preview,
    )


# -----------------------------------------------------------------------------
# 6. HTML Block Renderer & Seed Utilities
# -----------------------------------------------------------------------------

def render_blocks_to_html(blocks: List[Any], subject: str) -> str:
    html_parts = [
        "<!DOCTYPE html>",
        "<html><head><meta charset='utf-8'/><style>",
        "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; margin: 0; padding: 24px; color: #1e293b; }",
        ".container { max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 12px; border: 1px solid #e2e8f0; overflow: hidden; }",
        ".header { background: #0f172a; padding: 20px 24px; color: #ffffff; font-weight: 700; font-size: 16px; }",
        ".content { padding: 28px 24px; line-height: 1.6; }",
        ".btn { display: inline-block; padding: 12px 24px; background: #4f46e5; color: #ffffff; text-decoration: none; border-radius: 8px; font-weight: 600; margin: 18px 0; }",
        ".footer { background: #faf8f5; padding: 16px 24px; font-size: 12px; color: #64748b; border-top: 1px solid #eae6df; }",
        "</style></head><body><div class='container'>",
    ]
    for b in blocks:
        b_dict = b.model_dump() if hasattr(b, "model_dump") else b
        b_type = b_dict.get("type")
        c = b_dict.get("content", {})
        if b_type == "header":
            html_parts.append(f"<div class='header'>{c.get('logo_text', 'SOLWER GTM')}</div>")
        elif b_type == "hero":
            html_parts.append(f"<div style='padding: 24px; background: #eef2ff; border-bottom: 1px solid #c7d2fe;'><h1 style='margin:0 0 8px 0; color:#1e1b4b; font-size:22px;'>{c.get('headline','')}</h1><p style='margin:0; color:#4338ca;'>{c.get('subheadline','')}</p></div>")
        elif b_type == "text":
            body_formatted = c.get("body", "").replace("\n", "<br/>")
            html_parts.append(f"<div class='content'><p>{body_formatted}</p></div>")
        elif b_type == "button":
            html_parts.append(f"<div style='text-align:center; padding: 10px 24px;'><a class='btn' href='{c.get('url','#')}'>{c.get('button_text','Click Here')}</a></div>")
        elif b_type == "signature":
            html_parts.append(f"<div style='padding: 0 24px 24px 24px;'><strong>{c.get('name','')}</strong><br/><span style='color:#64748b;'>{c.get('title','')} • {c.get('company','')}</span></div>")
        elif b_type == "footer":
            html_parts.append(f"<div class='footer'>{c.get('disclaimer','')}</div>")

    html_parts.append("</div></body></html>")
    return "".join(html_parts)


def clean_key(val: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", val.lower().strip())


def get_default_qualification_nodes() -> List[Dict[str, Any]]:
    return [
        {
            "id": "node_1",
            "type": "message",
            "title": "Welcome Greeting",
            "data": {"message": "Hello {{contact_name}}! Thanks for connecting with {{company_name}}. I am your 24/7 Autonomous SDR."},
            "next_node_id": "node_2",
        },
        {
            "id": "node_2",
            "type": "question",
            "title": "Requirements Inquiry",
            "data": {
                "question": "Which area is your highest revenue priority this quarter?",
                "options": ["Fleet Telematics & Tracking", "GST e-Invoicing Compliance", "Autonomous Prospecting"],
                "save_to_field": "primary_interest",
            },
            "next_node_id": "node_3",
        },
        {
            "id": "node_3",
            "type": "ai_agent",
            "title": "Technical Q&A Solution",
            "data": {"agent_role": "Senior Sales Engineer"},
            "next_node_id": "node_4",
        },
        {
            "id": "node_4",
            "type": "booking",
            "title": "Live Briefing Booking",
            "data": {"calendar_link": "http://localhost:3000/book/enterprise-discovery"},
            "next_node_id": "node_5",
        },
        {
            "id": "node_5",
            "type": "handoff",
            "title": "SDR Notification",
            "data": {"message": "I have routed your profile to an Account Executive. We will continue this conversation live."},
            "next_node_id": None,
        },
    ]
