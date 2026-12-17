"""Per-user notification read cursors.

Notifications themselves are a read-model aggregation over existing domain
tables (signals, conversations, tasks, projects, meetings). This table only
stores how far each user has "seen" each category, which keeps the feature
cheap: no duplicated notification rows, no fan-out writes on every domain
event.
"""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class UserNotificationCursor(Base):
    """Last-seen timestamp for a (user, organization, category) triple."""

    __tablename__ = "user_notification_cursors"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "organization_id", "category", name="uq_notification_cursor"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # signals | messages | tasks | projects | meetings
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, onupdate=now
    )
