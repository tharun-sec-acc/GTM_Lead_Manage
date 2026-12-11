from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class ProductCatalogItem(Base):
    """Product or service in the customer's catalogue."""

    __tablename__ = "commerce_products"
    __table_args__ = (
        UniqueConstraint("organization_id", "sku", name="uq_commerce_product_org_sku"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="Service", server_default="Service", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", server_default="USD", nullable=False)
    recurring_interval: Mapped[str | None] = mapped_column(String(20), nullable=True)  # month, year, or None (one-time)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Quote(Base):
    """CPQ Quote tied to a deal, lead, and organization."""

    __tablename__ = "commerce_quotes"
    __table_args__ = (
        UniqueConstraint("organization_id", "quote_number", name="uq_commerce_quote_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quote_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    deal_id: Mapped[str | None] = mapped_column(
        ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lead_id: Mapped[str | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    customer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_email: Mapped[str] = mapped_column(String(160), nullable=False)
    subtotal: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    discount_amount: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    tax_amount: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", server_default="USD", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", server_default="draft", nullable=False)  # draft, sent, accepted, rejected, expired
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    items: Mapped[list["QuoteItem"]] = relationship(
        "QuoteItem", back_populates="quote", cascade="all, delete-orphan", order_by="QuoteItem.position"
    )


class QuoteItem(Base):
    """Line item in a CPQ quote."""

    __tablename__ = "commerce_quote_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    quote_id: Mapped[str] = mapped_column(
        ForeignKey("commerce_quotes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[str | None] = mapped_column(
        ForeignKey("commerce_products.id", ondelete="SET NULL"), nullable=True
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, default=1.0, server_default="1.0", nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    discount_pct: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    total_price: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    quote: Mapped["Quote"] = relationship("Quote", back_populates="items")


class ProposalContract(Base):
    """Formal proposal and signed contract with e-signature audit trail."""

    __tablename__ = "commerce_proposals_contracts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quote_id: Mapped[str | None] = mapped_column(
        ForeignKey("commerce_quotes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    deal_id: Mapped[str | None] = mapped_column(
        ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", server_default="draft", nullable=False)  # draft, sent, signed, expired
    content_html: Mapped[str] = mapped_column(Text, nullable=False)
    e_signature_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    e_signature_email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Invoice(Base):
    """Commercial invoice with tax, GST, and payment tracking."""

    __tablename__ = "commerce_invoices"
    __table_args__ = (
        UniqueConstraint("organization_id", "invoice_number", name="uq_commerce_invoice_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    quote_id: Mapped[str | None] = mapped_column(
        ForeignKey("commerce_quotes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    deal_id: Mapped[str | None] = mapped_column(
        ForeignKey("crm_opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    customer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_email: Mapped[str] = mapped_column(String(160), nullable=False)
    amount: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    tax_amount: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", server_default="USD", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", server_default="draft", nullable=False)  # draft, issued, paid, overdue, cancelled
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, index=True, nullable=True)
    signature_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    signature_email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    signature_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    signature_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signature_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    signature_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class InvoiceDocumentEvent(Base):
    """Append-only audit trail for shared invoice documents (view, sign, download, pay)."""

    __tablename__ = "commerce_invoice_document_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("commerce_invoices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)  # shared, viewed, signed, downloaded, payment_started
    actor_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PaymentLink(Base):
    """Payment checkout link generated via Stripe / Razorpay."""

    __tablename__ = "commerce_payment_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_id: Mapped[str | None] = mapped_column(
        ForeignKey("commerce_invoices.id", ondelete="SET NULL"), nullable=True, index=True
    )
    quote_id: Mapped[str | None] = mapped_column(
        ForeignKey("commerce_quotes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), default="mock", server_default="mock", nullable=False)  # stripe, razorpay, mock
    payment_url: Mapped[str] = mapped_column(String(512), nullable=False)
    amount: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", server_default="USD", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", server_default="active", nullable=False)  # active, completed, cancelled, expired
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
