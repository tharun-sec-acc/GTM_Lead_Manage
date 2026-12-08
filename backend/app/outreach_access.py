from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext
from app.models import Campaign, EmailAttachment, EmailMessage, EmailReply, Enrollment, SalesTask


def scoped_outreach(model, ctx: TenantContext):
    query = select(model)
    if ctx.is_anonymous_fallback:
        return query

    enrollments = select(Enrollment.id).join(Campaign).where(Campaign.organization_id == ctx.org_id)
    if model is Enrollment:
        return query.where(Enrollment.id.in_(enrollments))
    if model is EmailMessage:
        return query.where(model.enrollment_id.in_(enrollments))
    if model is EmailReply:
        return query.where(or_(
            EmailReply.enrollment_id.in_(enrollments),
            EmailReply.enrollment_id.is_(None) & (EmailReply.organization_id == ctx.org_id),
        ))
    if model is SalesTask:
        replies = select(EmailReply.id).where(EmailReply.enrollment_id.in_(enrollments))
        return query.where(SalesTask.reply_id.in_(replies))
    if model is EmailAttachment:
        messages = select(EmailMessage.id).where(EmailMessage.enrollment_id.in_(enrollments))
        return query.where(or_(
            EmailAttachment.message_id.in_(messages),
            EmailAttachment.message_id.is_(None) & (EmailAttachment.organization_id == ctx.org_id),
        ))
    return query.where(model.organization_id == ctx.org_id)


def require_outreach_record(session: Session, model, item_id: str, ctx: TenantContext):
    item = session.scalar(scoped_outreach(model, ctx).where(model.id == item_id))
    if item is None:
        raise HTTPException(404, "Record not found.")
    return item


def outreach_attachments(session: Session, ids: list[str], ctx: TenantContext):
    attachments = session.scalars(scoped_outreach(EmailAttachment, ctx).where(
        EmailAttachment.id.in_(ids),
        EmailAttachment.upload_status == "complete",
    )).all()
    if len(attachments) != len(set(ids)):
        raise HTTPException(404, "Attachment not found.")
    return attachments
