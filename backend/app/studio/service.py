"""Business logic and simulation engine for OmniBot & Template Studio."""

import re
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.conversations.providers import ProviderError, WhatsAppManagementClient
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
    WhatsAppTemplateSubmission,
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


def get_whatsapp_template(
    session: Session, org_id: str, template_id: str, *, lock: bool = False,
) -> Optional[WhatsAppTemplate]:
    query = select(WhatsAppTemplate).where(
        WhatsAppTemplate.id == template_id,
        WhatsAppTemplate.organization_id == org_id,
    )
    return session.scalar(query.with_for_update() if lock else query)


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
        quality_rating="UNKNOWN",
    )
    session.add(template)
    session.flush()
    return template


def update_whatsapp_template(
    session: Session, org_id: str, template_id: str, data: WhatsAppTemplateUpdate
) -> Optional[WhatsAppTemplate]:
    template = get_whatsapp_template(session, org_id, template_id, lock=True)
    if not template:
        return None
    if template.linked_to_meta:
        raise ValueError("Edit submitted templates in WhatsApp Manager.")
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


def _template_component(kind: str, text: str, examples: list[str]) -> dict:
    text = text.strip()
    if not text:
        raise ValueError(f"Enter the template {kind.lower()} text.")
    placeholders = set(re.findall(r"\{\{([1-9][0-9]?)\}\}", text))
    remainder = re.sub(r"\{\{[1-9][0-9]?\}\}", "", text)
    if "{{" in remainder or "}}" in remainder:
        raise ValueError(f"Use numbered placeholders in the {kind.lower()}, for example {{{{1}}}}.")
    if placeholders != {str(index) for index in range(1, len(examples) + 1)} or any(
        not example.strip() or len(example.strip()) > 100 for example in examples
    ):
        raise ValueError(f"Provide one example for each {kind.lower()} placeholder in numbered order.")
    component = {"type": kind, "text": text}
    if kind == "HEADER":
        component["format"] = "TEXT"
    if examples:
        values = [example.strip() for example in examples]
        component["example"] = {"header_text": values} if kind == "HEADER" else {"body_text": [values]}
    return component


def _template_payload(template: WhatsAppTemplate, samples: WhatsAppTemplateSubmission) -> dict:
    if template.category not in {"MARKETING", "UTILITY"} or template.header_type not in {"NONE", "TEXT"}:
        raise ValueError("Submit text-based marketing and utility templates here. Use WhatsApp Manager for media or authentication templates.")
    components = []
    if template.header_type == "TEXT":
        components.append(_template_component("HEADER", template.header_content or "", [samples.header_example] if samples.header_example else []))
    components.append(_template_component("BODY", template.body_text, samples.body_examples))
    if template.footer_text:
        components.append({"type": "FOOTER", "text": template.footer_text})
    if template.buttons:
        buttons = []
        for button in template.buttons:
            button_type = button["type"]
            result = {"type": button_type, "text": button["text"]}
            if button_type == "URL":
                link = button.get("url") or ""
                parsed = urlsplit(link)
                if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or "{{" in link:
                    raise ValueError("Enter a fixed web address for each URL button.")
                result["url"] = link
            elif button_type == "PHONE_NUMBER":
                phone = button.get("phone_number") or ""
                if not re.fullmatch(r"\+[1-9][0-9]{6,14}", phone):
                    raise ValueError("Enter an international phone number for each call button.")
                result["phone_number"] = phone
            elif button_type != "QUICK_REPLY":
                raise ValueError("Remove unsupported buttons before submitting.")
            buttons.append(result)
        components.append({"type": "BUTTONS", "buttons": buttons})
    return {"name": template.name, "language": template.language, "category": template.category, "components": components}


def _record_meta_template(template: WhatsAppTemplate, response: dict) -> WhatsAppTemplate:
    external_id = str(response.get("id") or "")
    if not re.fullmatch(r"[0-9]{1,40}", external_id):
        raise ProviderError("Meta did not return a template ID. Check WhatsApp Manager before retrying.")
    raw_status = response.get("status")
    status = raw_status.lower() if isinstance(raw_status, str) and re.fullmatch(r"[A-Z_]{1,30}", raw_status) else "unknown"
    template.meta_template_id = external_id
    template.meta_status = "in_review" if status == "pending" else status
    quality = response.get("quality_score")
    score = quality.get("score") if isinstance(quality, dict) else None
    template.quality_rating = score if score in ("GREEN", "YELLOW", "RED") else "UNKNOWN"
    template.updated_at = now()
    return template


def refresh_whatsapp_template(template: WhatsAppTemplate, client: WhatsAppManagementClient) -> WhatsAppTemplate:
    if not template.linked_to_meta:
        raise ValueError("Submit a draft to Meta before checking its review status.")
    match = next(
        (item for item in client.list_templates(name=template.name, language=template.language) if str(item.get("id")) == template.meta_template_id),
        None,
    )
    if not match:
        raise ValueError("This template was not found in the connected WhatsApp account. Check the account or template in WhatsApp Manager.")
    return _record_meta_template(template, match)


def submit_whatsapp_template_to_meta(
    template: WhatsAppTemplate, client: WhatsAppManagementClient, samples: WhatsAppTemplateSubmission,
) -> WhatsAppTemplate:
    if template.linked_to_meta:
        return refresh_whatsapp_template(template, client)
    payload = _template_payload(template, samples)
    existing = client.list_templates(name=template.name, language=template.language)
    if any(item.get("name") == template.name and item.get("language") == template.language for item in existing):
        raise ValueError("A template with this name and language already exists in Meta. Check WhatsApp Manager before submitting a differently named draft.")
    return _record_meta_template(template, client.create_template(payload))


def delete_whatsapp_template(session: Session, org_id: str, template_id: str) -> bool:
    template = get_whatsapp_template(session, org_id, template_id, lock=True)
    if not template:
        return False
    if template.linked_to_meta:
        raise ValueError("Submitted templates are managed in WhatsApp Manager.")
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
    bot = get_bot(session, org_id, bot_id)
    if not bot:
        raise LookupError("Bot flow not found.")
    return execute_bot_turn(bot.nodes or get_default_qualification_nodes(), req)


def _input_value(value: str, kind: str, options: list[str]) -> str | None:
    if not value:
        return None
    if kind == "email" and not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", value):
        return None
    if kind == "phone":
        value = re.sub(r"[ ().-]", "", value)
        return value if re.fullmatch(r"\+[1-9][0-9]{6,14}", value) else None
    if kind == "date":
        try:
            return date.fromisoformat(value).isoformat() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else None
        except ValueError:
            return None
    if kind == "choice":
        return next((choice for choice in options if choice.casefold() == value.casefold()), None)
    return value


def _branch_target(data: dict, node: dict, user_input: str, variables: dict) -> tuple[str | None, str]:
    field = data.get("field")
    fallback = data.get("default_node_id") or node.get("next_node_id")
    actual = variables.get(field, "") if isinstance(field, str) and field else user_input
    actual = str(actual).casefold()
    for branch in data.get("branches") or []:
        expected = str(branch.get("value", "")).casefold()
        operator = branch.get("operator", "contains")
        matched = (
            (operator == "contains" and bool(expected) and expected in actual)
            or (operator == "equals" and actual == expected)
            or (operator == "is_set" and bool(actual))
            or (operator == "is_empty" and not actual)
        )
        if matched and branch.get("next_node_id"):
            return branch["next_node_id"], "branch_matched"
    return fallback, "default_branch"


def execute_bot_turn(nodes: list[dict], req: BotSimulationRequest) -> BotSimulationResponse:
    """Run a bounded, side-effect-free turn for preview and inbox delivery."""
    state = req.session_state or {}
    variables = state.get("captured")
    captured = dict(variables) if isinstance(variables, dict) else {}
    user_input = req.message.strip()
    previous_input = state.get("last_input")
    if not user_input and state.get("resume_pending") and isinstance(previous_input, str):
        user_input = previous_input[:4000]
    node_map = {node["id"]: node for node in nodes}
    node_id = state.get("current_node_id")
    if not isinstance(node_id, str):
        node_id = None
    if not node_id and not state.get("completed"):
        node_id = nodes[0]["id"] if nodes else None
    awaiting_input = state.get("awaiting_input", bool(state.get("current_node_id")))
    completed = bool(state.get("completed"))
    replies = []
    quick_replies = []
    trace = []
    is_handoff = False
    outcome = "completed"
    context = {
        **captured, "contact_name": req.contact_name or "there",
        "company_name": req.company_name or "your company", "user_input": user_input,
    }

    def render(text):
        return re.sub(r"\{\{([A-Za-z0-9_.]+)\}\}", lambda match: str(context.get(match[1], match[0])), str(text))

    for _ in range(1 if req.single_step else 24):
        if completed or not node_id:
            break
        node = node_map.get(node_id)
        if not node:
            trace.append({"node_id": node_id, "node_type": "unknown", "title": "Missing step", "outcome": "invalid_target", "next_node_id": None})
            outcome = "invalid_flow"
            break
        node_type = node["type"]
        data = node.get("data") or {}
        target = node.get("next_node_id")
        event = "advanced"
        if node_type == "question":
            prompt = render(data.get("question") or "Could you provide more details?")
            options = [str(option).strip() for option in (data.get("options") or []) if str(option).strip()]
            if awaiting_input:
                value = _input_value(user_input, data.get("input_type", "text"), options)
                if value is not None:
                    field = data.get("save_to_field") or "notes"
                    captured[field] = context[field] = value
                    event = "answer_saved"
                else:
                    retries = {
                        "email": "Enter a valid email address.",
                        "phone": "Enter the number with its international country code.",
                        "date": "Enter a date in YYYY-MM-DD format.",
                        "choice": "Choose one of the listed options.",
                    }
                    replies.append(BotReplyItem(text=retries.get(data.get("input_type"), "Enter a response to continue.")))
                    event = "invalid_answer"
            else:
                replies.append(BotReplyItem(text=prompt))
                event = "question_shown"
            awaiting_input = event != "answer_saved"
            if awaiting_input:
                quick_replies = options
                target = node_id
                outcome = "waiting_for_input"
        elif node_type in {"condition", "switch"}:
            target, event = _branch_target(data, node, user_input, context)
        elif node_type == "message":
            replies.append(BotReplyItem(
                text=render(data.get("message") or "Thank you for reaching out."),
                buttons=data.get("buttons"), media_url=data.get("media_url"),
            ))
            event = "reply_prepared"
        elif node_type == "ai_agent":
            replies.append(BotReplyItem(text=generate_mock_ai_agent_reply(user_input, context["company_name"])))
            event = "scripted_reply"
        elif node_type == "booking":
            link = data.get("calendar_link")
            if link:
                replies.append(BotReplyItem(text=f"Choose a time here: {link}"))
                event = "booking_link_prepared"
            else:
                event = "booking_link_missing"
        elif node_type == "handoff":
            replies.append(BotReplyItem(text=render(data.get("message") or "A team member can help with your request.")))
            target = None
            is_handoff = True
            event = outcome = "handoff_requested"
        elif node_type not in {"trigger"}:
            target = None
            event = outcome = "unsupported_step"

        trace.append({
            "node_id": node_id, "node_type": node_type, "title": node.get("title", ""),
            "outcome": event, "next_node_id": target,
        })
        node_id = target
        if outcome != "completed" or not node_id:
            break
    else:
        outcome = "paused" if req.single_step else "step_limit"

    return BotSimulationResponse(
        replies=replies, quick_replies=quick_replies, captured_lead_fields=captured,
        next_state={
            "current_node_id": node_id, "captured": captured, "awaiting_input": awaiting_input,
            "last_input": user_input if outcome == "paused" else "",
            "resume_pending": outcome == "paused",
            "completed": outcome in {"completed", "handoff_requested", "unsupported_step", "invalid_flow"},
        },
        is_human_handoff=is_handoff, outcome=outcome, trace=trace,
        action_logs=[f"{entry['title']}: {entry['outcome'].replace('_', ' ')}" for entry in trace],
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
            html_parts.append(f"<div class='header'>{c.get('logo_text', 'INSIGHT PILOTS')}</div>")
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
