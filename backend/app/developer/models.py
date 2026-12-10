"""Scoped tenant API keys for the developer platform.

Keys look like ``ipk_<48 hex>``. Only the SHA-256 hash is stored; the plaintext
is returned exactly once at creation/rotation. Scopes are free-form strings
(e.g. ``leads:read``, ``contacts:write``, ``webhooks:manage``) enforced by the
``require_api_key`` dependency.
"""
import hashlib
import secrets
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    from uuid import uuid4

    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


def generate_api_key() -> tuple[str, str, str]:
    """Return (plaintext_key, key_hash, display_prefix)."""
    plaintext = "ipk_" + secrets.token_hex(24)
    return plaintext, hash_api_key(plaintext), plaintext[:12]


def hash_api_key(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


class DeveloperApiKey(Base):
    __tablename__ = "developer_api_keys"
    __table_args__ = (
        Index("ix_dev_api_keys_org", "organization_id", "revoked_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # First characters of the plaintext key, safe to display in lists.
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    # e.g. ["leads:read", "contacts:write"] — empty list means read-only baseline.
    scopes: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Lifetime authenticated-request counter for usage metering.
    request_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    @property
    def is_active(self) -> bool:
        if self.revoked_at is not None:
            return False
        if self.expires_at is not None:
            expiry = self.expires_at
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry <= now():
                return False
        return True
