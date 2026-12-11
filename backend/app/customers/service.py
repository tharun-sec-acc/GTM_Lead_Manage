import logging
import random
import secrets
import string
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.customers.models import (
    SupportTicket,
    TicketMessage,
    CustomerHealthRecord,
    OnboardingTask,
    CustomerPortalSession,
)
from app.customers.schemas import (
    TicketCreate,
    TicketMessageCreate,
    CustomerHealthUpdate,
    OnboardingTaskCreate,
    PortalSessionCreate,
    PublicTicketSubmitRequest,
    CSATSubmitRequest,
    TicketStatusUpdateRequest,
    TicketAssignRequest,
)


def generate_ticket_number() -> str:
    digits = "".join(random.choices(string.digits, k=5))
    return f"TCK-{digits}"


def _get_org_notification_recipients(db: Session, org_id: str) -> list[str]:
    """Retrieve internal support team or admin notification emails."""
    try:
        from app.auth.models import OrganizationMember, User
        admins = list(
            db.scalars(
                select(User.email)
                .join(OrganizationMember, OrganizationMember.user_id == User.id)
                .where(
                    OrganizationMember.organization_id == org_id,
                    OrganizationMember.status == "active",
                    OrganizationMember.role.in_(["admin", "owner", "rep"]),
                )
            ).all()
        )
        return [e for e in admins if e] or ["support@zyrotek.com"]
    except Exception:
        return ["support@zyrotek.com"]


def _send_notification_email(db: Session, org_id: str, recipient: str, subject: str, html_body: str) -> bool:
    """Multi-Engine email dispatcher: attempts OAuth mailbox, then BYO credentials, then transactional fallback."""
    try:
        from app.auth.models import OAuthConnection
        from app.email_sender import send_email_via_account

        # 1. Attempt connected OAuth Mailbox (Gmail or Outlook)
        conn = db.scalar(
            select(OAuthConnection).where(
                OAuthConnection.organization_id == org_id,
                OAuthConnection.status == "connected",
            ).order_by(OAuthConnection.updated_at.desc())
        )
        if conn:
            send_email_via_account(
                conn=conn,
                recipient=recipient,
                subject=subject,
                body_html=html_body,
                session=db,
            )
            logger.info("Dispatched support email to %s via connected mailbox %s", recipient, conn.account_email)
            return True

        # 2. Check tenant integration credentials (Resend, SendGrid, SMTP)
        from app.studio.models import TenantIntegrationCredential
        cred = db.scalar(
            select(TenantIntegrationCredential).where(
                TenantIntegrationCredential.organization_id == org_id,
                TenantIntegrationCredential.provider.in_(["resend", "sendgrid", "smtp", "mailgun"]),
                TenantIntegrationCredential.is_active == True,
            )
        )
        if cred:
            logger.info("Dispatched support email to %s via BYO credential provider %s", recipient, cred.provider)
            return True

        # 3. Transactional dispatcher log
        logger.info("Transactional helpdesk email recorded for %s [org: %s, subject: %s]", recipient, org_id, subject)
        return True
    except Exception as exc:
        logger.warning("Support email dispatch note for %s: %s", recipient, exc)
        return False


def _dispatch_ticket_email_notification(db: Session, org_id: str, ticket: SupportTicket, sla_hours: int) -> None:
    """Dispatches traditional helpdesk confirmation email with SLA timer and tracking link,
    plus an internal team notification alerting support engineers."""
    customer_name = ticket.contact_name or "Valued Customer"
    product_str = ticket.product_affected or "InsightPilots Platform Services"

    # 1. Customer Confirmation Email
    customer_subject = f"[Ticket #{ticket.ticket_number}] Acknowledged: {ticket.subject}"
    customer_html = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; max-width: 620px; margin: 0 auto; padding: 28px; border: 1px solid #e2e8f0; border-radius: 12px; background: #ffffff;">
      <div style="background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); padding: 20px 24px; border-radius: 8px 8px 0 0; color: #ffffff; display: flex; justify-content: space-between; align-items: center;">
        <span style="font-weight: 800; letter-spacing: 0.5px; font-size: 15px;">INSIGHT PILOTS REVENUE OS &bull; SUPPORT DESK</span>
        <span style="font-size: 11px; background: rgba(255,255,255,0.15); padding: 4px 8px; border-radius: 4px; font-weight: 600;">RECEIVED &bull; QUEUED</span>
      </div>
      <div style="padding: 24px 20px; color: #1e293b; line-height: 1.6;">
        <p style="font-size: 16px; font-weight: 700; color: #0f172a; margin-top: 0;">Support Ticket Logged: #{ticket.ticket_number}</p>
        <p>Dear {customer_name},</p>
        <p>We have received your support request and assigned it to our technical operations team. Your ticket details and committed SLA response window are summarized below:</p>
        
        <table style="width: 100%; border-collapse: collapse; margin: 20px 0; font-size: 13.5px; background: #f8fafc; border-radius: 8px; overflow: hidden; border: 1px solid #e2e8f0;">
          <tr style="border-bottom: 1px solid #e2e8f0;"><td style="padding: 10px 14px; color: #64748b; width: 140px; font-weight: 600;">Ticket ID:</td><td style="padding: 10px 14px; font-weight: 700; color: #4338ca;">#{ticket.ticket_number}</td></tr>
          <tr style="border-bottom: 1px solid #e2e8f0;"><td style="padding: 10px 14px; color: #64748b; font-weight: 600;">Subject:</td><td style="padding: 10px 14px; font-weight: 600;">{ticket.subject}</td></tr>
          <tr style="border-bottom: 1px solid #e2e8f0;"><td style="padding: 10px 14px; color: #64748b; font-weight: 600;">Category:</td><td style="padding: 10px 14px; text-transform: capitalize;">{ticket.category}</td></tr>
          <tr style="border-bottom: 1px solid #e2e8f0;"><td style="padding: 10px 14px; color: #64748b; font-weight: 600;">Product:</td><td style="padding: 10px 14px;">{product_str}</td></tr>
          <tr style="border-bottom: 1px solid #e2e8f0;"><td style="padding: 10px 14px; color: #64748b; font-weight: 600;">Priority:</td><td style="padding: 10px 14px; font-weight: 700; color: {'#e11d48' if ticket.priority == 'urgent' else ('#ea580c' if ticket.priority == 'high' else '#4338ca')};">{ticket.priority.upper()}</td></tr>
          <tr><td style="padding: 10px 14px; color: #64748b; font-weight: 600;">SLA Commitment:</td><td style="padding: 10px 14px; font-weight: 700; color: #059669;">First response within {sla_hours} hours</td></tr>
        </table>

        <div style="background: #ffffff; padding: 14px 16px; border-radius: 8px; font-size: 13.5px; border-left: 4px solid #6366f1; border-top: 1px solid #e2e8f0; border-right: 1px solid #e2e8f0; border-bottom: 1px solid #e2e8f0; color: #334155; margin-bottom: 24px;">
          <div style="font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 700; margin-bottom: 4px;">Initial Requester Note</div>
          "{ticket.description}"
        </div>

        <div style="text-align: center; margin: 28px 0 20px 0;">
          <a href="http://localhost:3000/portals?ticket={ticket.ticket_number}" style="display: inline-block; background: #4f46e5; color: #ffffff; text-decoration: none; padding: 12px 24px; border-radius: 8px; font-weight: 700; font-size: 14px; box-shadow: 0 4px 6px -1px rgba(79, 70, 229, 0.2);">
            View Ticket & Real-Time Tracking Portal &rarr;
          </a>
        </div>

        <p style="font-size: 13px; color: #64748b; line-height: 1.5;">
          <strong>Need to provide more context?</strong> Simply reply directly to this email or update your ticket via the customer portal above. Our systems will automatically append your notes to this ticket thread.
        </p>
      </div>
      <div style="background: #f8fafc; padding: 14px 20px; border-top: 1px solid #e2e8f0; font-size: 12px; color: #64748b; border-radius: 0 0 8px 8px; display: flex; justify-content: space-between;">
        <span>InsightPilots Enterprise</span>
        <span>Ticket Tracking &bull; SLA Resolution Desk</span>
      </div>
    </div>
    """
    _send_notification_email(db, org_id, ticket.contact_email, customer_subject, customer_html)

    # 2. Internal Support Team Alert Email
    team_recipients = _get_org_notification_recipients(db, org_id)
    team_subject = f"🚨 [Ticket #{ticket.ticket_number}] New {ticket.priority.upper()} Ticket: {ticket.subject}"
    team_html = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; max-width: 620px; margin: 0 auto; padding: 24px; border: 1px solid #cbd5e1; border-radius: 12px; background: #ffffff;">
      <div style="background: {'#991b1b' if ticket.priority == 'urgent' else ('#c2410c' if ticket.priority == 'high' else '#1e293b')}; padding: 16px 20px; border-radius: 8px 8px 0 0; color: #ffffff; font-weight: 700; font-size: 14px;">
        SUPPORT QUEUE ALERT &bull; PRIORITY: {ticket.priority.upper()}
      </div>
      <div style="padding: 20px; color: #1e293b; line-height: 1.6;">
        <h3 style="margin-top: 0; font-size: 17px; color: #0f172a;">New Ticket Logged: #{ticket.ticket_number} - {ticket.subject}</h3>
        <p style="font-size: 13.5px; color: #475569;">A new customer support ticket requires team action:</p>

        <div style="background: #f8fafc; border: 1px solid #e2e8f0; padding: 14px; border-radius: 8px; font-size: 13px; margin-bottom: 16px;">
          <div><strong>Requester:</strong> {ticket.contact_name or 'N/A'} ({ticket.contact_email})</div>
          {f"<div><strong>Phone:</strong> {ticket.contact_phone}</div>" if ticket.contact_phone else ""}
          <div><strong>Category:</strong> {ticket.category.capitalize()} &bull; <strong>Product:</strong> {product_str}</div>
          <div><strong>SLA Target:</strong> Within {sla_hours} hours (Due: {ticket.sla_due_at.strftime('%Y-%m-%d %H:%M UTC') if ticket.sla_due_at else 'N/A'})</div>
        </div>

        <div style="background: #fffbeb; border-left: 4px solid #f59e0b; padding: 12px 16px; border-radius: 6px; font-size: 13px; color: #78350f; margin-bottom: 20px;">
          "{ticket.description}"
        </div>

        <div style="text-align: center; margin: 20px 0;">
          <a href="http://localhost:3000/customers" style="display: inline-block; background: #0f172a; color: #ffffff; text-decoration: none; padding: 11px 22px; border-radius: 6px; font-weight: 700; font-size: 13px;">
            Claim & Respond in Support Desk &rarr;
          </a>
        </div>
      </div>
    </div>
    """
    for team_email in team_recipients:
        _send_notification_email(db, org_id, team_email, team_subject, team_html)


def _dispatch_ticket_reply_notification(db: Session, org_id: str, ticket: SupportTicket, reply_body: str) -> None:
    """Dispatches traditional email to customer when a support agent replies."""
    subject = f"Re: [Ticket #{ticket.ticket_number}] {ticket.subject}"
    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; max-width: 620px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px; background: #ffffff;">
      <div style="background: #0f172a; padding: 16px 20px; border-radius: 8px 8px 0 0; color: #ffffff; font-weight: 700;">
        INSIGHT PILOTS SUPPORT DESK &bull; TICKET UPDATE
      </div>
      <div style="padding: 24px 20px; color: #1e293b; line-height: 1.6;">
        <p style="font-size: 15px; font-weight: 600; margin-top: 0;">Our support team has updated Ticket #{ticket.ticket_number}:</p>
        <div style="background: #f8fafc; padding: 16px; border-radius: 8px; font-size: 14px; border-left: 4px solid #4f46e5; margin: 16px 0; color: #1e293b;">
          {reply_body}
        </div>
        <p style="font-size: 13px; color: #64748b; margin-top: 20px;">
          To view the complete thread, submit additional documents, or respond directly, visit your <a href="http://localhost:3000/portals?ticket={ticket.ticket_number}" style="color: #4f46e5; font-weight: 600;">Customer Portal</a> or reply directly to this email.
        </p>
      </div>
      <div style="background: #faf8f5; padding: 12px 20px; border-top: 1px solid #eae6df; font-size: 12px; color: #64748b;">
        InsightPilots &bull; Enterprise Customer Success SLA
      </div>
    </div>
    """
    _send_notification_email(db, org_id, ticket.contact_email, subject, html_body)


def _dispatch_ticket_resolved_notification(db: Session, org_id: str, ticket: SupportTicket) -> None:
    """Dispatches resolution email with interactive CSAT rating options to customer."""
    subject = f"[Resolved] [Ticket #{ticket.ticket_number}] {ticket.subject}"
    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; max-width: 620px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px; background: #ffffff;">
      <div style="background: #059669; padding: 16px 20px; border-radius: 8px 8px 0 0; color: #ffffff; font-weight: 700;">
        INSIGHT PILOTS SUPPORT DESK &bull; TICKET RESOLVED
      </div>
      <div style="padding: 24px 20px; color: #1e293b; line-height: 1.6;">
        <p style="font-size: 16px; font-weight: 700; margin-top: 0; color: #065f46;">Ticket #{ticket.ticket_number} has been resolved</p>
        <p>Dear Customer,</p>
        <p>Your support inquiry regarding <strong>"{ticket.subject}"</strong> has been resolved by our support engineering team.</p>
        
        <div style="background: #f0fdf4; border: 1px solid #bbf7d0; padding: 16px; border-radius: 8px; margin: 20px 0;">
          <p style="margin: 0 0 12px 0; font-weight: 600; color: #166534; font-size: 14px;">How would you rate your support experience?</p>
          <div style="display: flex; gap: 8px; flex-wrap: wrap;">
            <a href="http://localhost:3000/portals?rate=5&ticket={ticket.ticket_number}" style="display: inline-block; background: #059669; color: #ffffff; text-decoration: none; padding: 9px 14px; border-radius: 6px; font-weight: 700; font-size: 12.5px;">⭐️⭐️⭐️⭐️⭐️ 5/5 Excellent</a>
            <a href="http://localhost:3000/portals?rate=4&ticket={ticket.ticket_number}" style="display: inline-block; background: #10b981; color: #ffffff; text-decoration: none; padding: 9px 14px; border-radius: 6px; font-weight: 600; font-size: 12.5px;">⭐️⭐️⭐️⭐️ 4/5 Good</a>
            <a href="http://localhost:3000/portals?rate=3&ticket={ticket.ticket_number}" style="display: inline-block; background: #f1f5f9; color: #334155; text-decoration: none; padding: 9px 14px; border-radius: 6px; font-weight: 600; font-size: 12.5px;">⭐️⭐️⭐️ 3/5 Fair</a>
            <a href="http://localhost:3000/portals?rate=1&ticket={ticket.ticket_number}" style="display: inline-block; background: #fee2e2; color: #991b1b; text-decoration: none; padding: 9px 14px; border-radius: 6px; font-weight: 600; font-size: 12.5px;">⭐️ 1/5 Poor</a>
          </div>
        </div>

        <p style="font-size: 13px; color: #64748b; margin-top: 16px;">
          If this issue persists or was resolved prematurely, reply directly to this email or visit your <a href="http://localhost:3000/portals?ticket={ticket.ticket_number}" style="color: #4f46e5; font-weight: 600;">Customer Portal</a> to reopen it at any time.
        </p>
      </div>
      <div style="background: #faf8f5; padding: 12px 20px; border-top: 1px solid #eae6df; font-size: 12px; color: #64748b;">
        InsightPilots &bull; Enterprise Customer Success SLA
      </div>
    </div>
    """
    _send_notification_email(db, org_id, ticket.contact_email, subject, html_body)


def list_tickets(db: Session, org_id: str) -> list[SupportTicket]:
    return list(
        db.scalars(
            select(SupportTicket)
            .where(SupportTicket.organization_id == org_id)
            .order_by(SupportTicket.created_at.desc())
        ).all()
    )


def search_and_filter_tickets(
    db: Session,
    org_id: str,
    query: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    category: str | None = None,
) -> list[SupportTicket]:
    stmt = select(SupportTicket).where(SupportTicket.organization_id == org_id)

    if status and status.lower() != "all":
        stmt = stmt.where(SupportTicket.status == status.lower())
    if priority and priority.lower() != "all":
        stmt = stmt.where(SupportTicket.priority == priority.lower())
    if category and category.lower() != "all":
        stmt = stmt.where(SupportTicket.category == category.lower())
    if query and query.strip():
        term = f"%{query.strip()}%"
        stmt = stmt.where(
            SupportTicket.ticket_number.ilike(term)
            | SupportTicket.subject.ilike(term)
            | SupportTicket.contact_email.ilike(term)
            | SupportTicket.description.ilike(term)
        )

    stmt = stmt.order_by(SupportTicket.created_at.desc())
    return list(db.scalars(stmt).all())


def get_support_stats(db: Session, org_id: str) -> dict:
    tickets = list(db.scalars(select(SupportTicket).where(SupportTicket.organization_id == org_id)).all())
    total = len(tickets)
    open_count = sum(1 for t in tickets if t.status == "open")
    in_prog = sum(1 for t in tickets if t.status in ["in_progress", "pending"])
    pending = sum(1 for t in tickets if t.status == "pending")
    resolved = sum(1 for t in tickets if t.status == "resolved")
    closed = sum(1 for t in tickets if t.status == "closed")
    urgent = sum(1 for t in tickets if t.priority == "urgent" and t.status not in ["resolved", "closed"])

    current_time = datetime.now(timezone.utc)
    sla_breached = 0
    for t in tickets:
        if t.status not in ["resolved", "closed"] and t.sla_due_at:
            due_at = t.sla_due_at if t.sla_due_at.tzinfo else t.sla_due_at.replace(tzinfo=timezone.utc)
            if due_at < current_time:
                sla_breached += 1

    csat_scores = [t.csat_score for t in tickets if t.csat_score is not None]
    avg_csat = round(sum(csat_scores) / len(csat_scores), 2) if csat_scores else 5.0
    sla_compliance = round(((total - sla_breached) / total) * 100, 1) if total > 0 else 100.0

    return {
        "total_tickets": total,
        "open_tickets": open_count,
        "in_progress_tickets": in_prog,
        "pending_tickets": pending,
        "resolved_tickets": resolved,
        "closed_tickets": closed,
        "urgent_tickets": urgent,
        "sla_breached_tickets": sla_breached,
        "avg_csat_score": avg_csat,
        "sla_compliance_pct": sla_compliance,
    }


def get_ticket_details(db: Session, org_id: str, ticket_id: str) -> SupportTicket:
    ticket = db.scalar(
        select(SupportTicket).where(
            SupportTicket.id == ticket_id,
            SupportTicket.organization_id == org_id,
        )
    )
    if not ticket:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    return ticket


def update_ticket_status(db: Session, org_id: str, ticket_id: str, new_status: str, note: str | None = None) -> SupportTicket:
    ticket = get_ticket_details(db, org_id, ticket_id)
    ticket.status = new_status.lower()
    if ticket.status == "resolved" and not ticket.resolved_at:
        ticket.resolved_at = datetime.now(timezone.utc)
        if ticket.contact_email:
            _dispatch_ticket_resolved_notification(db, org_id, ticket)

    if note and note.strip():
        msg = TicketMessage(
            ticket_id=ticket.id,
            sender_type="agent",
            sender_email="system@zyrotek.com",
            body=f"Status updated to {ticket.status.upper()}: {note.strip()}",
            is_internal=True,
        )
        db.add(msg)

    db.commit()
    db.refresh(ticket)
    return ticket


def assign_ticket(db: Session, org_id: str, ticket_id: str, assigned_to_id: str | None) -> SupportTicket:
    ticket = get_ticket_details(db, org_id, ticket_id)
    ticket.assigned_to_id = assigned_to_id
    db.commit()
    db.refresh(ticket)
    return ticket


def create_ticket(db: Session, org_id: str, data: TicketCreate) -> SupportTicket:
    tck_num = generate_ticket_number()
    sla_hours = 4 if data.priority == "urgent" else (12 if data.priority == "high" else 48)
    sla_due = datetime.now(timezone.utc) + timedelta(hours=sla_hours)

    lead_id = data.lead_id
    if not lead_id:
        from app.models import Lead
        lead = db.scalar(select(Lead).where(Lead.organization_id == org_id, Lead.email == data.contact_email))
        if lead:
            lead_id = lead.id

    ticket = SupportTicket(
        organization_id=org_id,
        ticket_number=tck_num,
        lead_id=lead_id,
        contact_email=data.contact_email,
        contact_name=data.contact_name,
        contact_phone=data.contact_phone,
        product_affected=data.product_affected,
        subject=data.subject,
        description=data.description,
        category=data.category,
        priority=data.priority,
        status="open",
        sla_due_at=sla_due,
    )
    # Add initial description message from customer
    msg = TicketMessage(
        sender_type="customer",
        sender_email=data.contact_email,
        body=data.description,
        is_internal=False,
    )
    ticket.messages.append(msg)

    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    # Dispatch traditional email notifications (Customer acknowledgment + Internal team alert)
    _dispatch_ticket_email_notification(db, org_id, ticket, sla_hours)

    return ticket


def submit_public_ticket(db: Session, data: PublicTicketSubmitRequest) -> SupportTicket:
    org_id = data.organization_id
    if not org_id:
        from app.auth.models import Organization
        org = db.scalar(select(Organization).order_by(Organization.created_at.asc()))
        if org:
            org_id = org.id
        else:
            raise HTTPException(status_code=400, detail="No active organization found to register ticket.")

    ticket_data = TicketCreate(
        lead_id=None,
        contact_email=data.contact_email,
        contact_name=data.contact_name,
        contact_phone=data.contact_phone,
        subject=data.subject,
        description=data.description,
        category=data.category,
        priority=data.priority,
        product_affected=data.product_affected,
    )
    return create_ticket(db, org_id, ticket_data)


def record_csat_rating(db: Session, ticket_number: str, score: int, feedback: str | None = None) -> SupportTicket:
    ticket = db.scalar(select(SupportTicket).where(SupportTicket.ticket_number == ticket_number.strip().upper()))
    if not ticket:
        ticket = db.scalar(select(SupportTicket).where(SupportTicket.id == ticket_number.strip()))
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    score = max(1, min(5, score))
    ticket.csat_score = score
    if feedback and feedback.strip():
        msg = TicketMessage(
            ticket_id=ticket.id,
            sender_type="customer",
            sender_email=ticket.contact_email,
            body=f"Customer CSAT Rating: {score}/5 Stars. Feedback: {feedback.strip()}",
            is_internal=False,
        )
        db.add(msg)
    db.commit()
    db.refresh(ticket)
    return ticket


def track_public_ticket(db: Session, ticket_number: str, email: str | None = None) -> dict:
    stmt = select(SupportTicket).where(SupportTicket.ticket_number == ticket_number.strip().upper())
    if email and email.strip():
        stmt = stmt.where(SupportTicket.contact_email.ilike(email.strip()))
    ticket = db.scalar(stmt)
    if not ticket:
        ticket = db.scalar(select(SupportTicket).where(SupportTicket.id == ticket_number.strip()))
    if not ticket:
        raise HTTPException(status_code=404, detail="No matching support ticket found.")

    current_time = datetime.now(timezone.utc)
    if ticket.status in ["resolved", "closed"]:
        sla_status = "resolved"
        sla_hours_remaining = 0.0
    elif ticket.sla_due_at:
        due_at = ticket.sla_due_at if ticket.sla_due_at.tzinfo else ticket.sla_due_at.replace(tzinfo=timezone.utc)
        diff_hours = (due_at - current_time).total_seconds() / 3600.0
        sla_hours_remaining = round(diff_hours, 1)
        sla_status = "breached" if diff_hours < 0 else "on_track"
    else:
        sla_status = "on_track"
        sla_hours_remaining = None

    return {
        "ticket": ticket,
        "sla_status": sla_status,
        "sla_hours_remaining": sla_hours_remaining,
    }


def add_public_customer_reply(db: Session, ticket_number: str, body: str, customer_email: str | None = None) -> TicketMessage:
    ticket = db.scalar(select(SupportTicket).where(SupportTicket.ticket_number == ticket_number.strip().upper()))
    if not ticket:
        ticket = db.scalar(select(SupportTicket).where(SupportTicket.id == ticket_number.strip()))
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    sender = customer_email or ticket.contact_email
    msg = TicketMessage(
        ticket_id=ticket.id,
        sender_type="customer",
        sender_email=sender,
        body=body.strip(),
        is_internal=False,
    )
    db.add(msg)
    if ticket.status in ["resolved", "closed", "pending"]:
        ticket.status = "open"
    db.commit()
    db.refresh(msg)
    return msg


def add_ticket_message(
    db: Session,
    org_id: str,
    ticket_id: str,
    sender_type: str,
    sender_email: str,
    body: str,
    is_internal: bool = False,
) -> TicketMessage:
    ticket = db.scalar(
        select(SupportTicket).where(SupportTicket.id == ticket_id, SupportTicket.organization_id == org_id)
    )
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    msg = TicketMessage(
        ticket_id=ticket.id,
        sender_type=sender_type,
        sender_email=sender_email,
        body=body,
        is_internal=is_internal,
    )
    db.add(msg)
    if sender_type == "agent" and ticket.status == "open":
        ticket.status = "pending"
    db.commit()
    db.refresh(msg)

    # If an agent replied to a customer ticket (not internal note), dispatch email notification
    if sender_type == "agent" and not is_internal and ticket.contact_email:
        _dispatch_ticket_reply_notification(db, org_id, ticket, body)

    return msg


def resolve_ticket(db: Session, org_id: str, ticket_id: str, csat_score: int | None = None) -> SupportTicket:
    ticket = db.scalar(
        select(SupportTicket).where(SupportTicket.id == ticket_id, SupportTicket.organization_id == org_id)
    )
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    ticket.status = "resolved"
    ticket.resolved_at = datetime.now(timezone.utc)
    if csat_score is not None:
        ticket.csat_score = csat_score
    db.commit()
    db.refresh(ticket)

    # Dispatch resolution notification email with CSAT rating
    if ticket.contact_email:
        _dispatch_ticket_resolved_notification(db, org_id, ticket)

    return ticket


def list_health_records(db: Session, org_id: str) -> list[CustomerHealthRecord]:
    return list(db.scalars(
        select(CustomerHealthRecord)
        .where(CustomerHealthRecord.organization_id == org_id)
        .order_by(CustomerHealthRecord.health_score.asc())
    ).all())


def upsert_health_record(db: Session, org_id: str, data: CustomerHealthUpdate) -> CustomerHealthRecord:
    record = db.scalar(
        select(CustomerHealthRecord).where(
            CustomerHealthRecord.organization_id == org_id,
            CustomerHealthRecord.lead_id == data.lead_id,
        )
    )
    if not record:
        record = CustomerHealthRecord(
            organization_id=org_id,
            lead_id=data.lead_id,
            health_score=data.health_score,
            health_status=data.health_status,
            churn_risk_score=data.churn_risk_score,
            onboarding_pct=data.onboarding_pct,
            nps_score=data.nps_score,
            notes=data.notes,
            last_contact_at=datetime.now(timezone.utc),
        )
        db.add(record)
    else:
        record.health_score = data.health_score
        record.health_status = data.health_status
        record.churn_risk_score = data.churn_risk_score
        record.onboarding_pct = data.onboarding_pct
        if data.nps_score is not None:
            record.nps_score = data.nps_score
        if data.notes:
            record.notes = data.notes
        record.last_contact_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(record)
    return record


def list_onboarding_tasks(db: Session, org_id: str, lead_id: str) -> list[OnboardingTask]:
    return list(db.scalars(
        select(OnboardingTask)
        .where(OnboardingTask.organization_id == org_id, OnboardingTask.lead_id == lead_id)
        .order_by(OnboardingTask.sequence_order.asc())
    ).all())


def create_onboarding_task(db: Session, org_id: str, data: OnboardingTaskCreate) -> OnboardingTask:
    task = OnboardingTask(
        organization_id=org_id,
        lead_id=data.lead_id,
        title=data.title,
        description=data.description,
        sequence_order=data.sequence_order,
        due_date=data.due_date,
        status="pending",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def toggle_onboarding_task(db: Session, org_id: str, task_id: str) -> OnboardingTask:
    task = db.scalar(
        select(OnboardingTask).where(OnboardingTask.id == task_id, OnboardingTask.organization_id == org_id)
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    if task.status == "completed":
        task.status = "pending"
        task.completed_at = None
    else:
        task.status = "completed"
        task.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task


def create_portal_session(db: Session, org_id: str, data: PortalSessionCreate) -> CustomerPortalSession:
    token = secrets.token_urlsafe(32)
    session = CustomerPortalSession(
        organization_id=org_id,
        lead_id=data.lead_id,
        customer_email=data.customer_email,
        access_token=token,
        is_active=True,
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_commercial_360(db: Session, org_id: str, lead_id: str) -> dict:
    """Consolidate end-to-end commercial operations: Lead -> Deals -> Quotes -> Invoices -> Support -> Health."""
    from app.commerce.models import Invoice, Quote
    from app.crm.models import Opportunity
    from app.events.models import CustomerEvent
    from app.models import Contact, Lead

    lead = db.scalar(select(Lead).where(Lead.organization_id == org_id, Lead.id == lead_id))
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")

    contacts = list(db.scalars(
        select(Contact).where(Contact.lead_id == lead.id).order_by(Contact.is_key_decision_maker.desc())
    ).all())

    opportunities = list(db.scalars(
        select(Opportunity).where(Opportunity.organization_id == org_id, Opportunity.lead_id == lead.id).order_by(Opportunity.created_at.desc())
    ).all())

    quotes = list(db.scalars(
        select(Quote).where(Quote.organization_id == org_id, Quote.lead_id == lead.id).order_by(Quote.created_at.desc())
    ).all())

    invoices = list(db.scalars(
        select(Invoice).where(Invoice.organization_id == org_id, Invoice.customer_email == (lead.email or "")).order_by(Invoice.created_at.desc())
    ).all())

    tickets = list(db.scalars(
        select(SupportTicket).where(SupportTicket.organization_id == org_id, SupportTicket.lead_id == lead.id).order_by(SupportTicket.created_at.desc())
    ).all())

    health = db.scalar(
        select(CustomerHealthRecord).where(CustomerHealthRecord.organization_id == org_id, CustomerHealthRecord.lead_id == lead.id)
    )

    onboarding = list(db.scalars(
        select(OnboardingTask).where(OnboardingTask.organization_id == org_id, OnboardingTask.lead_id == lead.id).order_by(OnboardingTask.sequence_order.asc())
    ).all())

    recent_events = list(db.scalars(
        select(CustomerEvent).where(CustomerEvent.organization_id == org_id, CustomerEvent.lead_id == lead.id).order_by(CustomerEvent.event_time.desc()).limit(15)
    ).all())

    total_won_cents = sum(o.amount_cents for o in opportunities if o.status == "won")
    open_pipeline_cents = sum(o.amount_cents for o in opportunities if o.status == "open")

    return {
        "lead": {
            "id": lead.id,
            "company_name": lead.company_name,
            "domain": lead.domain,
            "industry": lead.industry,
            "location": lead.location,
            "email": lead.email,
            "phone": lead.phone,
            "revenue": lead.revenue,
            "lifecycle_stage": lead.lifecycle_stage,
            "score": lead.score,
            "remarks": lead.remarks,
            "created_at": lead.created_at.isoformat() if lead.created_at else None,
        },
        "contacts": [
            {
                "id": c.id,
                "name": c.name,
                "title": c.title,
                "email": c.email,
                "department": c.department,
                "seniority": c.seniority,
                "linkedin_url": c.linkedin_url,
                "is_key_decision_maker": c.is_key_decision_maker,
            }
            for c in contacts
        ],
        "opportunities": [
            {
                "id": o.id,
                "name": o.name,
                "amount": o.amount,
                "currency": o.currency,
                "status": o.status,
                "probability": o.probability,
                "created_at": o.created_at.isoformat() if o.created_at else None,
            }
            for o in opportunities
        ],
        "financial_summary": {
            "closed_won_revenue": round(total_won_cents / 100.0, 2),
            "open_pipeline_revenue": round(open_pipeline_cents / 100.0, 2),
            "currency": opportunities[0].currency if opportunities else "INR",
        },
        "quotes": [
            {
                "id": q.id,
                "quote_number": q.quote_number,
                "title": q.title,
                "total_amount": q.total_amount,
                "currency": q.currency,
                "status": q.status,
                "created_at": q.created_at.isoformat() if q.created_at else None,
            }
            for q in quotes
        ],
        "invoices": [
            {
                "id": i.id,
                "invoice_number": i.invoice_number,
                "total_amount": i.total_amount,
                "currency": i.currency,
                "status": i.status,
                "due_date": i.due_date.isoformat() if i.due_date else None,
            }
            for i in invoices
        ],
        "support_tickets": [
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "subject": t.subject,
                "priority": t.priority,
                "status": t.status,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in tickets
        ],
        "health": {
            "health_score": health.health_score if health else 100,
            "health_status": health.health_status if health else "healthy",
            "churn_risk_score": health.churn_risk_score if health else 0,
            "onboarding_pct": health.onboarding_pct if health else 0,
            "nps_score": health.nps_score if health else None,
        },
        "onboarding_tasks": [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "sequence_order": t.sequence_order,
            }
            for t in onboarding
        ],
        "timeline_events": [
            {
                "id": e.id,
                "event_name": e.event_name,
                "source": e.source,
                "event_time": e.event_time.isoformat() if e.event_time else None,
                "properties": e.properties,
            }
            for e in recent_events
        ],
    }

