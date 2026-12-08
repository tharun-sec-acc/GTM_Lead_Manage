from sqlalchemy.orm import Session

from app.models import Suppression, WorkspaceMailSuppression


def is_suppressed(session: Session, email: str, organization_id: str | None) -> bool:
    return bool(session.get(Suppression, email) or (
        organization_id and session.get(WorkspaceMailSuppression, (organization_id, email))
    ))


def suppress_address(session: Session, email: str, reason: str, organization_id: str | None) -> None:
    if is_suppressed(session, email, organization_id):
        return
    if organization_id:
        session.add(WorkspaceMailSuppression(organization_id=organization_id, email=email, reason=reason))
    else:
        session.add(Suppression(email=email, reason=reason))
