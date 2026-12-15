"""Bind each PostgreSQL session to one verified workspace."""
from sqlalchemy import event, text
from sqlalchemy.orm import Session


def _apply_tenant(session, transaction, connection):
    connection.execute(
        text("SELECT set_config('insightpilots.organization_id', :org, true)"),
        {"org": session.info["tenant_id"]},
    )


def bind_tenant(session: Session, organization_id: str) -> None:
    """Call only after authenticating membership or resolving a trusted job owner."""
    if session.get_bind().dialect.name != "postgresql":
        return
    if not organization_id:
        raise ValueError("An organization is required")
    if "tenant_id" in session.info:
        if session.info["tenant_id"] != organization_id:
            raise ValueError("Use a fresh session for a different organization")
        return
    session.info["tenant_id"] = organization_id
    # Membership lookup may have already started the first transaction.
    connection = session.connection()
    _apply_tenant(session, None, connection)
    event.listen(session, "after_begin", _apply_tenant)
