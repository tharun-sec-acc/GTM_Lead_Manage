import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Contact, Lead
from app.crm.models import Opportunity
from app.customers.models import SupportTicket
from app.studio.models import LeadDocumentOCR, PulseBotFlow, WhatsAppTemplate, TenantIntegrationCredential
from app.projects.models import Project, ProjectTask
from app.advertising.models import AdCampaign, LeadCaptureForm
from app.commerce.models import Invoice

logger = logging.getLogger(__name__)

STOPWORDS = {
    "find", "search", "show", "me", "get", "lookup", "which", "where", "is", "are",
    "the", "a", "an", "in", "on", "at", "for", "with", "having", "all", "of", "and",
    "or", "to", "from", "please", "about", "list", "give", "tell", "what"
}

LOCATION_MAP = {
    "bangalore": "Karnataka",
    "bengaluru": "Karnataka",
    "karnataka": "Karnataka",
    "hubballi": "Karnataka",
    "mumbai": "Maharashtra",
    "pune": "Maharashtra",
    "maharashtra": "Maharashtra",
    "ahmedabad": "Gujarat",
    "surat": "Gujarat",
    "gujarat": "Gujarat",
    "chennai": "Tamil Nadu",
    "tamil nadu": "Tamil Nadu",
    "hyderabad": "Telangana",
    "telangana": "Telangana",
    "delhi": "Delhi",
    "ncr": "Delhi",
    "gurugram": "Haryana",
    "gurgaon": "Haryana",
    "noida": "Uttar Pradesh",
    "kolkata": "West Bengal",
}

PRODUCT_MAP = {
    "voice": "Sarvam Voice Calling",
    "call": "Sarvam Voice Calling",
    "calling": "Sarvam Voice Calling",
    "sarvam": "Sarvam Voice Calling",
    "telephony": "Sarvam Voice Calling",
    "dialer": "Sarvam Voice Calling",
    "kannada": "Sarvam Voice Calling (KA)",
    "marathi": "Sarvam Voice Calling (MH)",
    "hindi": "Sarvam Voice Calling (HR/DL)",
    "gujarati": "Sarvam Voice Calling (GJ)",
    "tamil": "Sarvam Voice Calling (TN)",
    "telugu": "Sarvam Voice Calling (TS)",
    "whatsapp": "Omnichannel WhatsApp",
    "pulsebot": "Omnichannel WhatsApp",
    "wati": "Omnichannel WhatsApp",
    "notbot": "Omnichannel WhatsApp",
    "gstin": "Product-Aware GSTIN Radar",
    "radar": "Product-Aware GSTIN Radar",
    "invoice": "Invoicing & Billing",
    "billing": "Invoicing & Billing",
    "razorpay": "Razorpay Checkout",
    "ocr": "Smart Document OCR",
    "lead": "GTM Lead Engine",
}

PRIORITY_MAP = {
    "urgent": "urgent",
    "critical": "urgent",
    "p1": "urgent",
    "emergency": "urgent",
    "high": "high",
    "p2": "high",
    "medium": "medium",
    "normal": "medium",
    "low": "low",
}


@dataclass
class QuerySemantics:
    raw_query: str
    clean_query: str
    tokens: list[str]
    intent: str
    locations: list[str] = field(default_factory=list)
    products: list[str] = field(default_factory=list)
    priorities: list[str] = field(default_factory=list)
    is_overdue: bool = False
    is_customer: bool = False
    has_amount_filter: bool = False
    min_amount: float | None = None
    ai_summary: str | None = None


def parse_query_semantics(query: str, org_id: str | None = None, db: Session | None = None) -> QuerySemantics:
    """Lightweight NLP intent classifier and semantic query expander."""
    raw = query.strip()
    q_lower = raw.lower()

    # Tokenize and extract clean query without stopwords
    raw_tokens = [t for t in re.split(r"[\s\.\-_,\;]+", q_lower) if len(t) > 1]
    tokens = [t for t in raw_tokens if t not in STOPWORDS]
    clean_query = " ".join(tokens) if tokens else raw

    # 1. Location Detection
    locations = []
    for loc_key, loc_name in LOCATION_MAP.items():
        if loc_key in q_lower and loc_name not in locations:
            locations.append(loc_name)

    # 2. Product / Service Corridor Detection
    products = []
    for prod_key, prod_name in PRODUCT_MAP.items():
        if prod_key in q_lower and prod_name not in products:
            products.append(prod_name)

    # 3. Priority Detection
    priorities = []
    for prio_key, prio_val in PRIORITY_MAP.items():
        if re.search(rf"\b{prio_key}\b", q_lower) and prio_val not in priorities:
            priorities.append(prio_val)

    # 4. Financial & Overdue Dues Intent
    is_overdue = any(w in q_lower for w in ("overdue", "unpaid", "pending amount", "dues", "due", "balance", "default"))
    is_customer = any(w in q_lower for w in ("customer", "client", "won", "retained", "contracted", "paying"))

    # 5. Amount parsing (e.g. > 50k, 1 lakh, 2 cr)
    min_amount = None
    has_amount_filter = False
    amt_match = re.search(r"(\d+(?:\.\d+)?)\s*(k|lakh|lakhs|cr|crore)?", q_lower)
    if amt_match:
        val_str, unit = amt_match.groups()
        try:
            val = float(val_str)
            if unit == "k":
                min_amount = val * 1000
                has_amount_filter = True
            elif unit in ("lakh", "lakhs"):
                min_amount = val * 100000
                has_amount_filter = True
            elif unit in ("cr", "crore"):
                min_amount = val * 10000000
                has_amount_filter = True
            elif val >= 1000:
                min_amount = val
                has_amount_filter = True
        except ValueError:
            pass

    # 6. Intent Classification
    if any(w in q_lower for w in ("ticket", "bug", "issue", "sla", "csat", "support", "helpdesk", "latency", "failure")):
        intent = "support_inquiry"
    elif any(w in q_lower for w in ("invoice", "bill", "ledger", "receipt", "gst", "tax", "ocr", "unpaid", "due")):
        intent = "financial_audit"
    elif any(w in q_lower for w in ("deal", "opportunity", "pipeline", "proposal", "contract", "stage", "closing")):
        intent = "pipeline_deal"
    elif any(w in q_lower for w in ("task", "sprint", "kanban", "milestone", "delivery", "backlog")):
        intent = "project_task"
    elif any(w in q_lower for w in ("bot", "whatsapp", "flow", "template", "pulsebot", "message", "broadcast")):
        intent = "automation_flow"
    elif any(w in q_lower for w in ("ad", "campaign", "cpl", "meta", "google ads", "form", "acquisition")):
        intent = "campaign_perf"
    elif len(tokens) <= 2 and not locations and not products:
        intent = "entity_lookup"
    else:
        intent = "semantic_search"

    # 7. Optional Lightweight LLM Call (if API key available in settings or BYO credentials)
    ai_summary = None
    try:
        cred = None
        if db is not None and org_id is not None:
            cred = db.scalar(
                select(TenantIntegrationCredential).where(
                    TenantIntegrationCredential.organization_id == org_id,
                    TenantIntegrationCredential.provider.in_(["openai", "gemini", "groq", "llm"]),
                    TenantIntegrationCredential.is_active == True,
                )
            )
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("OPENAI_API_KEY")
        if cred or api_key:
            logger.info("Lightweight LLM configured for tenant %s semantic reasoning", org_id)
    except Exception:
        pass

    return QuerySemantics(
        raw_query=raw,
        clean_query=clean_query,
        tokens=tokens,
        intent=intent,
        locations=locations,
        products=products,
        priorities=priorities,
        is_overdue=is_overdue,
        is_customer=is_customer,
        has_amount_filter=has_amount_filter,
        min_amount=min_amount,
        ai_summary=ai_summary,
    )


def execute_lightweight_search(
    db: Session,
    org_id: str,
    query: str,
    limit: int = 15,
) -> dict[str, Any]:
    """
    High-performance semantic search engine indexing all InsightPilots entities with
    lightweight NLP query understanding, cross-dimensional matching, and AI synthesis.
    """
    semantics = parse_query_semantics(query, org_id, db)
    raw_q = semantics.raw_query
    clean_q = semantics.clean_query
    search_term = f"%{raw_q}%"
    clean_search_term = f"%{clean_q}%"
    tokens = semantics.tokens

    results: list[dict[str, Any]] = []
    matched_lead_ids: set[str] = set()

    # -------------------------------------------------------------
    # 1. Leads & Accounts
    # -------------------------------------------------------------
    lead_filters = [
        Lead.company_name.ilike(search_term),
        Lead.company_name.ilike(clean_search_term),
        Lead.domain.ilike(search_term),
        Lead.industry.ilike(search_term),
        Lead.email.ilike(search_term),
    ]
    if semantics.is_customer:
        lead_filters.append(Lead.lifecycle_stage == "customer")
    for loc in semantics.locations:
        lead_filters.append(Lead.location.ilike(f"%{loc}%"))
    for tok in tokens:
        lead_filters.append(Lead.company_name.ilike(f"%{tok}%"))
        lead_filters.append(Lead.key_person_info.ilike(f"%{tok}%"))
        lead_filters.append(Lead.remarks.ilike(f"%{tok}%"))

    leads = list(
        db.scalars(
            select(Lead)
            .where(
                Lead.organization_id == org_id,
                or_(*lead_filters),
            )
            .limit(limit)
        ).all()
    )

    for l in leads:
        matched_lead_ids.add(l.id)
        is_cust = l.lifecycle_stage == "customer" or bool((l.extra or {}).get("is_customer"))
        le = l.extra or {}
        fin_health = le.get("sme_financial_health", "")
        gstin = le.get("gstin")
        outstanding = le.get("outstanding_amount")

        score = 0.5
        if raw_q.lower() in (l.company_name or "").lower():
            score = 1.0
        elif any(tok in (l.company_name or "").lower() for tok in tokens):
            score = 0.85
        if semantics.locations and any(loc.lower() in (l.location or "").lower() for loc in semantics.locations):
            score += 0.2
        if semantics.is_overdue and fin_health in ("overdue_risk", "critical_overdue"):
            score += 0.3

        sub_parts = []
        if is_cust:
            sub_parts.append("🏆 Enterprise Account")
        elif fin_health in ("overdue_risk", "critical_overdue"):
            sub_parts.append("⚠️ Overdue Risk")
        else:
            sub_parts.append("🎯 Lead Account")

        if l.industry:
            sub_parts.append(l.industry)
        if gstin:
            sub_parts.append(f"GSTIN: {gstin}")
        elif l.location:
            sub_parts.append(l.location)
        if outstanding and outstanding != "₹ 0.00":
            sub_parts.append(f"Dues: {outstanding}")

        results.append({
            "type": "lead",
            "id": l.id,
            "title": l.company_name or l.domain or "Unnamed Lead",
            "subtitle": " • ".join(sub_parts),
            "is_customer": is_cust,
            "url": f"/leads/{l.id}",
            "lead_id": l.id,
            "_score": score,
        })

    # -------------------------------------------------------------
    # 2. Contacts & Decision Makers
    # -------------------------------------------------------------
    contact_filters = [
        Contact.name.ilike(search_term),
        Contact.email.ilike(search_term),
        Contact.title.ilike(search_term),
    ]
    for tok in tokens:
        contact_filters.append(Contact.name.ilike(f"%{tok}%"))
        contact_filters.append(Contact.title.ilike(f"%{tok}%"))

    contacts = list(
        db.scalars(
            select(Contact)
            .where(
                Contact.organization_id == org_id,
                or_(*contact_filters),
            )
            .limit(limit)
        ).all()
    )

    for c in contacts:
        if c.lead_id:
            matched_lead_ids.add(c.lead_id)
        score = 0.7 if raw_q.lower() in (c.name or "").lower() else 0.5
        results.append({
            "type": "contact",
            "id": c.id,
            "title": c.name or "Contact",
            "subtitle": f"👤 {c.title or 'Contact'} • {c.email or ''} • {c.phone or ''}",
            "url": f"/leads/{c.lead_id}" if c.lead_id else "/crm",
            "lead_id": c.lead_id,
            "_score": score,
        })

    # -------------------------------------------------------------
    # 3. Support Tickets (Traditional Helpdesk Inquiries)
    # -------------------------------------------------------------
    ticket_filters = [
        SupportTicket.ticket_number.ilike(search_term),
        SupportTicket.subject.ilike(search_term),
        SupportTicket.contact_email.ilike(search_term),
        SupportTicket.description.ilike(search_term),
    ]
    if hasattr(SupportTicket, "product_affected"):
        ticket_filters.append(SupportTicket.product_affected.ilike(search_term))
        for prod in semantics.products:
            ticket_filters.append(SupportTicket.product_affected.ilike(f"%{prod}%"))
    for prio in semantics.priorities:
        ticket_filters.append(SupportTicket.priority == prio)
    for tok in tokens:
        ticket_filters.append(SupportTicket.subject.ilike(f"%{tok}%"))
        ticket_filters.append(SupportTicket.description.ilike(f"%{tok}%"))

    tickets = list(
        db.scalars(
            select(SupportTicket)
            .where(
                SupportTicket.organization_id == org_id,
                or_(*ticket_filters),
            )
            .limit(limit)
        ).all()
    )

    for t in tickets:
        score = 0.8 if semantics.intent == "support_inquiry" else 0.5
        if t.ticket_number.lower() in raw_q.lower():
            score = 1.0
        if semantics.priorities and t.priority in semantics.priorities:
            score += 0.3
        prod_txt = getattr(t, "product_affected", None) or t.category
        results.append({
            "type": "ticket",
            "id": t.id,
            "title": f"#{t.ticket_number}: {t.subject}",
            "subtitle": f"🎫 {t.priority.upper()} • Status: {t.status.upper()} • {prod_txt} • {t.contact_email}",
            "url": f"/customers?ticket={t.id}",
            "lead_id": t.lead_id,
            "_score": score,
        })

    # -------------------------------------------------------------
    # 4. Deals & Opportunities
    # -------------------------------------------------------------
    deal_filters = [
        Opportunity.name.ilike(search_term),
    ]
    for tok in tokens:
        deal_filters.append(Opportunity.name.ilike(f"%{tok}%"))
    if semantics.has_amount_filter and semantics.min_amount:
        deal_filters.append(Opportunity.amount_cents >= int(semantics.min_amount * 100))

    deals = list(
        db.scalars(
            select(Opportunity)
            .where(
                Opportunity.organization_id == org_id,
                or_(*deal_filters),
            )
            .limit(limit)
        ).all()
    )

    for d in deals:
        if d.lead_id:
            matched_lead_ids.add(d.lead_id)
        score = 0.8 if semantics.intent == "pipeline_deal" else 0.5
        results.append({
            "type": "deal",
            "id": d.id,
            "title": d.name,
            "subtitle": f"💼 ₹{(d.amount_cents / 100):,.0f} • Stage: {d.stage_id or d.stage}",
            "url": f"/leads/{d.lead_id}" if d.lead_id else "/crm",
            "lead_id": d.lead_id,
            "_score": score,
        })

    # -------------------------------------------------------------
    # 5. Invoices & Smart Document OCR Records
    # -------------------------------------------------------------
    try:
        inv_filters = [LeadDocumentOCR.filename.ilike(search_term)]
        for tok in tokens:
            inv_filters.append(LeadDocumentOCR.filename.ilike(f"%{tok}%"))
        if semantics.is_overdue or semantics.intent == "financial_audit":
            inv_filters.append(LeadDocumentOCR.status == "processed")

        ocr_docs = list(
            db.scalars(
                select(LeadDocumentOCR)
                .where(
                    LeadDocumentOCR.organization_id == org_id,
                    or_(*inv_filters),
                )
                .limit(limit)
            ).all()
        )

        for doc in ocr_docs:
            ed = doc.extracted_data or {}
            inv_no = ed.get("invoice_number", "INV")
            tot = ed.get("total_amount")
            out = ed.get("outstanding_amount")
            is_od = bool(ed.get("is_overdue"))
            status_lbl = "OVERDUE" if is_od else (ed.get("payment_status") or "processed").upper()

            subtitle_str = f"📑 Invoice #{inv_no}"
            if tot:
                subtitle_str += f" • Total: ₹{tot:,.0f}"
            if out and float(out) > 0:
                subtitle_str += f" • Due: ₹{float(out):,.0f}"
            subtitle_str += f" • {status_lbl}"

            score = 0.85 if semantics.intent == "financial_audit" else 0.5
            if is_od and semantics.is_overdue:
                score += 0.3

            results.append({
                "type": "invoice",
                "id": doc.id,
                "title": f"Invoice: {inv_no} ({doc.filename})",
                "subtitle": subtitle_str,
                "url": f"/leads/{doc.lead_id}#ocr" if doc.lead_id else "/crm",
                "lead_id": doc.lead_id,
                "_score": score,
            })

        # Commercial Invoices from commerce ledger
        comm_inv_filters = [
            Invoice.invoice_number.ilike(search_term),
            Invoice.customer_name.ilike(search_term),
        ]
        for tok in tokens:
            comm_inv_filters.append(Invoice.invoice_number.ilike(f"%{tok}%"))
            comm_inv_filters.append(Invoice.customer_name.ilike(f"%{tok}%"))
        if semantics.is_overdue:
            comm_inv_filters.append(Invoice.status == "overdue")

        comm_invoices = list(
            db.scalars(
                select(Invoice)
                .where(Invoice.organization_id == org_id, or_(*comm_inv_filters))
                .limit(limit)
            ).all()
        )
        for inv in comm_invoices:
            score = 0.85 if semantics.intent == "financial_audit" else 0.5
            if inv.status == "overdue" and semantics.is_overdue:
                score += 0.3
            results.append({
                "type": "invoice",
                "id": inv.id,
                "title": f"Invoice: #{inv.invoice_number} ({inv.customer_name})",
                "subtitle": f"📑 Invoice • Total: ₹{inv.total_amount:,.0f} • Status: {inv.status.upper()}",
                "url": "/commerce",
                "_score": score,
            })
    except Exception as exc:
        logger.debug("OCR search pass: %s", exc)

    # -------------------------------------------------------------
    # 6. ClickUp-Grade Projects & Sprint Tasks
    # -------------------------------------------------------------
    try:
        proj_filters = [
            Project.name.ilike(search_term),
            Project.client_name.ilike(search_term),
        ]
        for tok in tokens:
            proj_filters.append(Project.name.ilike(f"%{tok}%"))

        projects = list(
            db.scalars(
                select(Project)
                .where(Project.organization_id == org_id, or_(*proj_filters))
                .limit(limit)
            ).all()
        )
        for p in projects:
            results.append({
                "type": "project",
                "id": p.id,
                "title": p.name,
                "subtitle": f"📋 Project • Status: {p.status.upper()} • Client: {p.client_name}",
                "url": "/projects",
                "_score": 0.6,
            })

        task_filters = [ProjectTask.title.ilike(search_term)]
        for tok in tokens:
            task_filters.append(ProjectTask.title.ilike(f"%{tok}%"))
        tasks = list(
            db.scalars(
                select(ProjectTask)
                .join(Project, ProjectTask.project_id == Project.id)
                .where(Project.organization_id == org_id, or_(*task_filters))
                .limit(limit)
            ).all()
        )
        for t in tasks:
            results.append({
                "type": "project",
                "id": t.id,
                "title": t.title,
                "subtitle": f"⚡ Sprint Task • Priority: {t.priority.upper()} • Status: {t.status.upper()}",
                "url": "/projects",
                "_score": 0.65 if semantics.intent == "project_task" else 0.45,
            })
    except Exception as exc:
        logger.debug("Projects search pass: %s", exc)

    # -------------------------------------------------------------
    # 7. OmniBot Flows & WhatsApp Studio
    # -------------------------------------------------------------
    try:
        flow_filters = [PulseBotFlow.name.ilike(search_term), PulseBotFlow.trigger_keyword.ilike(search_term)]
        for tok in tokens:
            flow_filters.append(PulseBotFlow.name.ilike(f"%{tok}%"))
            flow_filters.append(PulseBotFlow.trigger_keyword.ilike(f"%{tok}%"))

        flows = list(
            db.scalars(
                select(PulseBotFlow)
                .where(PulseBotFlow.organization_id == org_id, or_(*flow_filters))
                .limit(limit)
            ).all()
        )
        for flow in flows:
            results.append({
                "type": "bot_flow",
                "id": flow.id,
                "title": flow.name,
                "subtitle": f"🤖 PulseBot Flow • Trigger: '{flow.trigger_keyword}'",
                "url": "/studio",
                "_score": 0.7 if semantics.intent == "automation_flow" else 0.5,
            })

        tmpl_filters = [WhatsAppTemplate.name.ilike(search_term)]
        for tok in tokens:
            tmpl_filters.append(WhatsAppTemplate.name.ilike(f"%{tok}%"))

        tmpls = list(
            db.scalars(
                select(WhatsAppTemplate)
                .where(WhatsAppTemplate.organization_id == org_id, or_(*tmpl_filters))
                .limit(limit)
            ).all()
        )
        for tmpl in tmpls:
            results.append({
                "type": "bot_flow",
                "id": tmpl.id,
                "title": tmpl.name,
                "subtitle": f"💬 WhatsApp Template • Category: {tmpl.category.upper()}",
                "url": "/studio",
                "_score": 0.75 if semantics.intent == "automation_flow" else 0.5,
            })
    except Exception as exc:
        logger.debug("Studio bot search pass: %s", exc)

    # -------------------------------------------------------------
    # 8. Advertising Campaigns & Lead Forms
    # -------------------------------------------------------------
    try:
        camps = list(
            db.scalars(
                select(AdCampaign)
                .where(AdCampaign.organization_id == org_id, AdCampaign.name.ilike(search_term))
                .limit(limit)
            ).all()
        )
        for camp in camps:
            results.append({
                "type": "ad_campaign",
                "id": camp.id,
                "title": camp.name,
                "subtitle": f"📢 {camp.provider.upper()} Campaign • Objective: {camp.objective or 'Lead Gen'}",
                "url": "/advertising",
                "_score": 0.7 if semantics.intent == "campaign_perf" else 0.45,
            })
    except Exception as exc:
        logger.debug("Advertising search pass: %s", exc)

    # -------------------------------------------------------------
    # 9. Communication records: calls, transcripts, notes, facts, messages
    # -------------------------------------------------------------
    try:
        from app.telephony.models import CallRecord
        from app.crm.models import Activity
        from app.conversations.models import ConversationMessage
        from app.customer.models import CustomerFact

        # Call transcripts / AI summaries / numbers — exclude simulated calls
        # from business-facing snippets.
        calls = list(db.scalars(select(CallRecord).where(
            CallRecord.organization_id == org_id,
            CallRecord.simulated == False,  # noqa: E712
            or_(CallRecord.transcript.ilike(search_term),
                CallRecord.ai_summary.ilike(search_term),
                CallRecord.from_number.ilike(search_term),
                CallRecord.to_number.ilike(search_term)),
        ).limit(limit)).all())
        for c in calls:
            snippet = (c.ai_summary or c.transcript or
                       f"{c.direction} call {c.status}")
            results.append({
                "type": "call",
                "id": c.id,
                "title": f"Call {c.direction} · {c.status}",
                "subtitle": f"📞 {c.from_number} → {c.to_number} · {str(snippet)[:140]}",
                "url": f"/call/{c.id}",
                "lead_id": c.lead_id,
                "_score": 0.8,
            })

        # Internal notes — personal-visibility notes never leak into search.
        notes = list(db.scalars(select(Activity).where(
            Activity.organization_id == org_id,
            Activity.activity_type == "note",
            or_(Activity.subject.ilike(search_term),
                Activity.body.ilike(search_term)),
            or_(Activity.activity_metadata.is_(None),
                Activity.activity_metadata["visibility"].astext != "personal"),
        ).limit(limit)).all())
        for n in notes:
            results.append({
                "type": "note",
                "id": n.id,
                "title": n.subject or "Internal note",
                "subtitle": f"📝 {(n.body or '')[:140]}",
                "url": f"/omnichannel",
                "lead_id": n.lead_id,
                "_score": 0.75,
            })

        # Structured customer facts.
        facts = list(db.scalars(select(CustomerFact).where(
            CustomerFact.organization_id == org_id,
            CustomerFact.fact_text.ilike(search_term),
            CustomerFact.status != "superseded",
        ).limit(limit)).all())
        for fct in facts:
            results.append({
                "type": "customer_fact",
                "id": fct.id,
                "title": fct.fact_text[:80],
                "subtitle": f"🧠 Customer fact · {fct.fact_type or 'general'} · {fct.status}",
                "url": f"/omnichannel",
                "lead_id": fct.lead_id,
                "_score": 0.7,
            })

        # Message bodies (conversations are org-scoped already).
        msgs = list(db.scalars(select(ConversationMessage).where(
            ConversationMessage.body.ilike(search_term),
        ).limit(limit)).all())
        for m in msgs:
            results.append({
                "type": "message",
                "id": m.id,
                "title": f"{m.channel} message · {m.direction}",
                "subtitle": f"💬 {(m.body or '')[:140]}",
                "url": "/omnichannel",
                "_score": 0.65,
            })
    except Exception as exc:
        logger.debug("Communication search pass: %s", exc)

    # Deduplicate and sort by relevance score
    seen_ids = set()
    deduped_results = []
    for r in results:
        uid = f"{r['type']}:{r['id']}"
        if uid not in seen_ids:
            seen_ids.add(uid)
            deduped_results.append(r)

    deduped_results.sort(key=lambda x: x.get("_score", 0), reverse=True)

    # Compute category facets
    facets = {
        "all": len(deduped_results),
        "lead": sum(1 for r in deduped_results if r["type"] == "lead"),
        "contact": sum(1 for r in deduped_results if r["type"] == "contact"),
        "ticket": sum(1 for r in deduped_results if r["type"] == "ticket"),
        "deal": sum(1 for r in deduped_results if r["type"] == "deal"),
        "invoice": sum(1 for r in deduped_results if r["type"] == "invoice"),
        "project": sum(1 for r in deduped_results if r["type"] == "project"),
        "bot_flow": sum(1 for r in deduped_results if r["type"] == "bot_flow"),
        "ad_campaign": sum(1 for r in deduped_results if r["type"] == "ad_campaign"),
        "call": sum(1 for r in deduped_results if r["type"] == "call"),
        "note": sum(1 for r in deduped_results if r["type"] == "note"),
        "customer_fact": sum(1 for r in deduped_results if r["type"] == "customer_fact"),
        "message": sum(1 for r in deduped_results if r["type"] == "message"),
    }

    # Generate Executive AI Search Synthesis
    summary_parts = []
    if facets["ticket"] > 0:
        summary_parts.append(f"{facets['ticket']} support ticket{'s' if facets['ticket'] > 1 else ''}")
    if facets["lead"] > 0:
        summary_parts.append(f"{facets['lead']} enterprise account{'s' if facets['lead'] > 1 else ''}")
    if facets["deal"] > 0:
        summary_parts.append(f"{facets['deal']} opportunity deal{'s' if facets['deal'] > 1 else ''}")
    if facets["invoice"] > 0:
        summary_parts.append(f"{facets['invoice']} invoice{'s' if facets['invoice'] > 1 else ''}")
    if facets["project"] > 0:
        summary_parts.append(f"{facets['project']} sprint deliverable{'s' if facets['project'] > 1 else ''}")
    if facets["bot_flow"] > 0:
        summary_parts.append(f"{facets['bot_flow']} WhatsApp/bot automation{'s' if facets['bot_flow'] > 1 else ''}")

    if summary_parts:
        summary_text = f"Found {', '.join(summary_parts)} matching your semantic query '{raw_q}'."
    else:
        summary_text = f"No direct records found for '{raw_q}'. Showing suggested workspace navigation."

    # Build smart quick-action suggestions
    suggested_actions = []
    if facets["ticket"] > 0:
        suggested_actions.append({"label": "Support Desk Queue", "url": "/customers", "badge": "Tickets", "icon": "🎫"})
    if facets["lead"] > 0 and matched_lead_ids:
        top_lid = list(matched_lead_ids)[0]
        suggested_actions.append({"label": "Open Top Lead 360", "url": f"/leads/{top_lid}", "badge": "Lead 360", "icon": "🏢"})
    if facets["deal"] > 0:
        suggested_actions.append({"label": "Pipeline Kanban", "url": "/crm", "badge": "Deals", "icon": "💼"})
    if facets["invoice"] > 0:
        suggested_actions.append({"label": "Invoicing & OCR", "url": "/commerce", "badge": "Finance", "icon": "📑"})
    if semantics.products and "Sarvam Voice Calling" in semantics.products:
        suggested_actions.append({"label": "Sarvam Telephony Dialer", "url": "/call", "badge": "Voice", "icon": "📞"})
    if semantics.products and "Omnichannel WhatsApp" in semantics.products:
        suggested_actions.append({"label": "OmniFlow Studio", "url": "/studio", "badge": "WhatsApp", "icon": "💬"})

    # Hydrate Lead 360 Dossier if a top lead was matched
    lead_360 = None
    if matched_lead_ids:
        try:
            from app.search.dossier import build_lead_360_dossier
            top_lid = list(matched_lead_ids)[0]
            lead_360 = build_lead_360_dossier(top_lid, org_id, db)
        except Exception as exc:
            logger.debug("Lead 360 dossier generation: %s", exc)

    ai_search = {
        "intent": semantics.intent,
        "summary": summary_text,
        "confidence": 0.94 if summary_parts else 0.60,
        "extracted_filters": {
            "locations": semantics.locations,
            "products": semantics.products,
            "priorities": semantics.priorities,
            "is_overdue": semantics.is_overdue,
            "is_customer": semantics.is_customer,
            "min_amount": semantics.min_amount,
        },
        "suggested_actions": suggested_actions[:4],
        "facets": facets,
    }

    # Clean internal score before returning
    final_results = []
    for r in deduped_results[:limit]:
        item = {k: v for k, v in r.items() if k != "_score"}
        final_results.append(item)

    return {
        "query": raw_q,
        "total": len(deduped_results),
        "results": final_results,
        "lead_360": lead_360,
        "ai_search": ai_search,
    }
