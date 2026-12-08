from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.crm.models import CrmTask
from app.models import Lead
from app.signals.models import AccountSignal
from app.signals.schemas import SignalActionRequest, SignalCreate, SignalStats


def list_signals(
    session: Session,
    org_id: str,
    signal_type: str | None = None,
    status: str | None = None,
    lead_id: str | None = None,
    limit: int = 50,
) -> list[dict]:
    query = select(AccountSignal, Lead.company_name).outerjoin(
        Lead, and_(AccountSignal.lead_id == Lead.id, Lead.organization_id == org_id)
    ).where(AccountSignal.organization_id == org_id)

    if signal_type:
        query = query.where(AccountSignal.signal_type == signal_type)
    if status:
        query = query.where(AccountSignal.status == status)
    if lead_id:
        query = query.where(AccountSignal.lead_id == lead_id)

    query = query.order_by(AccountSignal.detected_at.desc()).limit(limit)
    rows = session.execute(query).all()

    result = []
    for signal, company_name in rows:
        d = {
            "id": signal.id,
            "organization_id": signal.organization_id,
            "lead_id": signal.lead_id,
            "company_name": company_name or "Target Account",
            "signal_type": signal.signal_type,
            "title": signal.title,
            "description": signal.description,
            "source_url": signal.source_url,
            "publisher": signal.publisher,
            "confidence_score": signal.confidence_score,
            "status": signal.status,
            "action_taken": signal.action_taken,
            "metadata_payload": signal.metadata_payload,
            "detected_at": signal.detected_at,
            "created_at": signal.created_at,
        }
        result.append(d)
    return result


def create_signal(session: Session, org_id: str, payload: SignalCreate) -> AccountSignal:
    lead = session.scalar(
        select(Lead).where(Lead.id == payload.lead_id, Lead.organization_id == org_id).with_for_update()
    )
    if not lead:
        raise LookupError("Company not found.")
    if payload.source_url:
        previous = session.scalar(
            select(AccountSignal).where(
                AccountSignal.organization_id == org_id,
                AccountSignal.lead_id == lead.id,
                AccountSignal.signal_type == payload.signal_type,
                AccountSignal.source_url == payload.source_url,
            ).order_by(AccountSignal.created_at).limit(1)
        )
        if previous:
            return previous

    signal = AccountSignal(
        organization_id=org_id,
        lead_id=payload.lead_id,
        signal_type=payload.signal_type,
        title=payload.title,
        description=payload.description,
        source_url=payload.source_url,
        publisher=payload.publisher,
        confidence_score=payload.confidence_score,
        metadata_payload={key: value for key, value in payload.metadata_payload.items() if key != "followup_task_id"},
        status="new",
    )
    session.add(signal)
    session.commit()
    session.refresh(signal)
    return signal


def action_signal(
    session: Session, org_id: str, signal_id: str, req: SignalActionRequest, user_id: str
) -> AccountSignal | None:
    signal = session.scalar(
        select(AccountSignal).where(
            AccountSignal.id == signal_id, AccountSignal.organization_id == org_id
        ).with_for_update()
    )
    if not signal:
        return None
    if signal.action_taken == "CRM follow-up task created" and signal.metadata_payload.get("followup_task_id"):
        return signal
    if signal.status != "new":
        raise ValueError("This signal has already been reviewed.")

    lead = session.scalar(select(Lead).where(Lead.id == signal.lead_id, Lead.organization_id == org_id))
    if not lead:
        return None

    details = [signal.description]
    if signal.source_url:
        details.append(f"Source: {signal.source_url}")
    if req.notes:
        details.append(req.notes)
    task = CrmTask(
        organization_id=org_id,
        lead_id=lead.id,
        title=f"Review signal: {signal.title}"[:300],
        description="\n\n".join(details),
        owner_id=user_id,
        created_by_id=user_id,
    )
    session.add(task)
    session.flush()
    signal.status = "actioned"
    signal.action_taken = "CRM follow-up task created"
    signal.metadata_payload = {**signal.metadata_payload, "followup_task_id": task.id}
    session.commit()
    session.refresh(signal)
    return signal


def dismiss_signal(session: Session, org_id: str, signal_id: str) -> AccountSignal | None:
    signal = session.scalar(
        select(AccountSignal).where(
            AccountSignal.id == signal_id, AccountSignal.organization_id == org_id
        ).with_for_update()
    )
    if not signal or signal.status == "dismissed":
        return signal
    if signal.status != "new":
        raise ValueError("This signal has already been reviewed.")
    signal.status = "dismissed"
    session.commit()
    session.refresh(signal)
    return signal


def get_signal_stats(session: Session, org_id: str) -> SignalStats:
    total = session.scalar(
        select(func.count(AccountSignal.id)).where(AccountSignal.organization_id == org_id)
    ) or 0
    new_count = session.scalar(
        select(func.count(AccountSignal.id)).where(
            AccountSignal.organization_id == org_id, AccountSignal.status == "new"
        )
    ) or 0
    resurrected = session.scalar(
        select(func.count(AccountSignal.id)).where(
            AccountSignal.organization_id == org_id, AccountSignal.status == "resurrected"
        )
    ) or 0
    leadership = session.scalar(
        select(func.count(AccountSignal.id)).where(
            AccountSignal.organization_id == org_id, AccountSignal.signal_type == "leadership_change"
        )
    ) or 0
    filings = session.scalar(
        select(func.count(AccountSignal.id)).where(
            AccountSignal.organization_id == org_id,
            AccountSignal.signal_type.in_(["rfq_filing", "mca_gst_change", "patent_grant"]),
        )
    ) or 0
    competitor = session.scalar(
        select(func.count(AccountSignal.id)).where(
            AccountSignal.organization_id == org_id,
            AccountSignal.signal_type.in_(["competitor_renewal", "competitor_review"]),
        )
    ) or 0

    followups = session.scalar(
        select(func.count(AccountSignal.id)).where(
            AccountSignal.organization_id == org_id,
            AccountSignal.action_taken == "CRM follow-up task created",
        )
    ) or 0

    return SignalStats(
        total_signals=total,
        new_signals=new_count,
        resurrected_deals=resurrected,
        followup_tasks=followups,
        leadership_triggers=leadership,
        filing_triggers=filings,
        competitor_triggers=competitor,
    )
