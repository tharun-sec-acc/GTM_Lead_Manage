"""One workspace owns the legacy feed until its tables support separate tenants."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Organization
from app.config import settings


def feed_owner(session: Session) -> str | None:
    configured = settings.market_feed_organization_id.strip()
    if configured:
        return configured
    if settings.environment.lower() == "production":
        return None
    return session.scalar(select(Organization.id).where(Organization.slug == settings.default_org_slug))
