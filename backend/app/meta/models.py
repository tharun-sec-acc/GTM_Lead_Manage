"""Meta (Facebook Login) OAuth state storage.

Covers WhatsApp Business, Messenger and Instagram — all provisioned through a
single Facebook Login for Business authorization. Tokens live on the shared
``OAuthConnection`` table (provider="meta"); discovered channel assets are
provisioned as ``ConversationAccount`` rows with encrypted page/system tokens.
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class MetaOAuthState(Base):
    __tablename__ = "meta_oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    browser_hash: Mapped[str] = mapped_column(String(64))
    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
