from datetime import datetime, timezone
import json
import logging
import random
import secrets
import string
from sqlalchemy import select
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.config import settings
from app.commerce.models import ProductCatalogItem, Quote, QuoteItem, ProposalContract, Invoice, PaymentLink
from app.commerce.razorpay import RazorpayService
from app.commerce.money import minor_units, money
from decimal import Decimal
from app.models import Lead
from app.tenant_integrations.service import get_tenant_credential
from app.crm.models import Activity, Opportunity
from app.commerce.schemas import (
    ProductCreate,
    QuoteCreate,
    ProposalCreate,
    ProposalSign,
    InvoiceCreate,
    PaymentLinkCreate,
    RazorpayOrderRequest,
    RazorpayOrderResponse,
    RazorpayPaymentVerifyRequest,
    RazorpayPaymentVerifyResponse,
    RazorpayPaymentLinkRequest,
    RazorpayPaymentLinkDetailResponse,
    RazorpaySubscriptionRequest,
    RazorpaySubscriptionResponse,
    RazorpayRefundRequest,
    RazorpayRefundResponse,
)
from app.observability.metrics import payment_events, webhook_events
from app.observability.spans import observed

logger = logging.getLogger(__name__)


def generate_number(prefix: str) -> str:
    digits = "".join(random.choices(string.digits, k=6))
    return f"{prefix}-{digits}"


def list_products(db: Session, org_id: str) -> list[ProductCatalogItem]:
    return list(db.scalars(
        select(ProductCatalogItem)
        .where(ProductCatalogItem.organization_id == org_id)
        .order_by(ProductCatalogItem.created_at.desc())
    ).all())


def create_product(db: Session, org_id: str, data: ProductCreate) -> ProductCatalogItem:
    existing = db.scalar(
        select(ProductCatalogItem).where(
            ProductCatalogItem.organization_id == org_id,
            ProductCatalogItem.sku == data.sku.strip(),
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail=f"Product with SKU '{data.sku}' already exists.")

    product = ProductCatalogItem(
        organization_id=org_id,
        name=data.name.strip(),
        sku=data.sku.strip(),
        category=data.category,
        description=data.description,
        unit_price=data.unit_price,
        currency=data.currency,
        recurring_interval=data.recurring_interval,
        is_active=data.is_active,
        metadata_json=data.metadata_json,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


def list_quotes(db: Session, org_id: str) -> list[Quote]:
    return list(db.scalars(
        select(Quote)
        .where(Quote.organization_id == org_id)
        .order_by(Quote.created_at.desc())
    ).all())


def create_quote(db: Session, org_id: str, user_id: str, data: QuoteCreate) -> Quote:
    if data.lead_id and not db.scalar(select(Lead.id).where(
        Lead.organization_id == org_id, Lead.id == data.lead_id,
    )):
        raise HTTPException(404, "Lead not found.")
    if data.deal_id and not db.scalar(select(Opportunity.id).where(
        Opportunity.organization_id == org_id, Opportunity.id == data.deal_id,
    )):
        raise HTTPException(404, "Opportunity not found.")
    product_ids = {item.product_id for item in data.items if item.product_id}
    if product_ids and set(db.scalars(select(ProductCatalogItem.id).where(
        ProductCatalogItem.organization_id == org_id, ProductCatalogItem.id.in_(product_ids),
    ))) != product_ids:
        raise HTTPException(404, "Product not found.")
    subtotal = Decimal(0)
    discount_sum = Decimal(0)
    tax = money(data.tax_amount, data.currency)

    items_to_add = []
    for idx, item_data in enumerate(data.items):
        if not 0 < item_data.quantity < 10**12 or not 0 <= item_data.discount_pct <= 100:
            raise HTTPException(422, "Invalid quantity or discount.")
        price = money(item_data.unit_price, data.currency)
        item_gross = money(Decimal(str(item_data.quantity)) * price, data.currency, calculated=True)
        item_discount = money(item_gross * Decimal(str(item_data.discount_pct)) / 100,
                              data.currency, calculated=True)
        item_total = item_gross - item_discount
        subtotal += item_gross
        discount_sum += item_discount

        items_to_add.append(
            QuoteItem(
                product_id=item_data.product_id,
                description=item_data.description,
                quantity=item_data.quantity,
                unit_price=item_data.unit_price,
                discount_pct=item_data.discount_pct,
                total_price=item_total,
                position=idx,
            )
        )

    total_amount = money(subtotal - discount_sum + tax, data.currency)
    quote_num = generate_number("QUO")

    quote = Quote(
        organization_id=org_id,
        quote_number=quote_num,
        title=data.title,
        deal_id=data.deal_id,
        lead_id=data.lead_id,
        customer_name=data.customer_name,
        customer_email=data.customer_email,
        subtotal=subtotal,
        discount_amount=discount_sum,
        tax_amount=tax,
        total_amount=total_amount,
        currency=data.currency,
        status="draft",
        expires_at=data.expires_at,
        notes=data.notes,
        terms=data.terms,
        created_by_id=user_id,
        items=items_to_add,
    )
    db.add(quote)
    db.commit()
    db.refresh(quote)
    return quote


def update_quote_status(db: Session, org_id: str, quote_id: str, new_status: str) -> Quote:
    quote = db.scalar(
        select(Quote).where(Quote.id == quote_id, Quote.organization_id == org_id)
    )
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found.")
    quote.status = new_status
    db.commit()
    db.refresh(quote)
    return quote


def create_proposal(db: Session, org_id: str, data: ProposalCreate) -> ProposalContract:
    proposal = ProposalContract(
        organization_id=org_id,
        quote_id=data.quote_id,
        deal_id=data.deal_id,
        title=data.title,
        status="draft",
        content_html=data.content_html,
        expires_at=data.expires_at,
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


def sign_proposal(db: Session, org_id: str, proposal_id: str, sign_data: ProposalSign, client_ip: str | None = None) -> ProposalContract:
    proposal = db.scalar(
        select(ProposalContract).where(ProposalContract.id == proposal_id, ProposalContract.organization_id == org_id)
    )
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found.")
    proposal.e_signature_name = sign_data.e_signature_name
    proposal.e_signature_email = sign_data.e_signature_email
    proposal.signed_at = datetime.now(timezone.utc)
    proposal.ip_address = client_ip
    proposal.status = "signed"

    # If linked to a quote, mark quote as accepted
    if proposal.quote_id:
        quote = db.scalar(select(Quote).where(Quote.id == proposal.quote_id, Quote.organization_id == proposal.organization_id))
        if quote:
            quote.status = "accepted"

    db.commit()
    db.refresh(proposal)
    return proposal


def list_invoices(db: Session, org_id: str) -> list[Invoice]:
    return list(db.scalars(
        select(Invoice)
        .where(Invoice.organization_id == org_id)
        .order_by(Invoice.created_at.desc())
    ).all())


def create_invoice(db: Session, org_id: str, data: InvoiceCreate) -> Invoice:
    if data.quote_id and not db.scalar(select(Quote.id).where(
        Quote.id == data.quote_id, Quote.organization_id == org_id,
    )):
        raise HTTPException(404, "Quote not found.")
    if data.deal_id and not db.scalar(select(Opportunity.id).where(
        Opportunity.id == data.deal_id, Opportunity.organization_id == org_id,
    )):
        raise HTTPException(404, "Opportunity not found.")
    invoice_num = generate_number("INV")
    amount = money(data.amount, data.currency)
    tax = money(data.tax_amount, data.currency)
    total_amount = money(amount + tax, data.currency)
    invoice = Invoice(
        organization_id=org_id,
        invoice_number=invoice_num,
        quote_id=data.quote_id,
        deal_id=data.deal_id,
        customer_name=data.customer_name,
        customer_email=data.customer_email,
        amount=amount,
        tax_amount=tax,
        total_amount=total_amount,
        currency=data.currency,
        status="draft",
        due_date=data.due_date,
        notes=data.notes,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


def mark_invoice_paid(db: Session, org_id: str, invoice_id: str, payment_method: str = "card") -> Invoice:
    invoice = db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.organization_id == org_id)
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    invoice.status = "paid"
    invoice.paid_at = datetime.now(timezone.utc)
    invoice.payment_method = payment_method
    db.commit()
    db.refresh(invoice)
    return invoice


def create_payment_link(db: Session, org_id: str, data: PaymentLinkCreate) -> PaymentLink:
    if not settings.provider_simulation_active:
        raise HTTPException(503, "Use the configured Razorpay payment link endpoint for live checkout.")
    if data.invoice_id and not db.scalar(select(Invoice.id).where(
        Invoice.id == data.invoice_id, Invoice.organization_id == org_id,
    )):
        raise HTTPException(404, "Invoice not found.")
    if data.quote_id and not db.scalar(select(Quote.id).where(
        Quote.id == data.quote_id, Quote.organization_id == org_id,
    )):
        raise HTTPException(404, "Quote not found.")
    token = secrets.token_urlsafe(24)
    payment_url = f"/pay/{token}"
    link = PaymentLink(
        organization_id=org_id,
        invoice_id=data.invoice_id,
        quote_id=data.quote_id,
        provider=data.provider,
        payment_url=payment_url,
        amount=data.amount,
        currency=data.currency,
        status="active",
        external_id=f"chk_{token[:12]}",
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


def get_public_proposal(db: Session, proposal_id: str) -> ProposalContract:
    proposal = db.scalar(
        select(ProposalContract).where(ProposalContract.id == proposal_id)
    )
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found or expired.")
    return proposal


def public_sign_proposal(
    db: Session,
    proposal_id: str,
    sign_data: ProposalSign,
    client_ip: str | None = None,
) -> ProposalContract:
    proposal = db.scalar(
        select(ProposalContract).where(ProposalContract.id == proposal_id)
    )
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found.")
    if proposal.status == "signed":
        return proposal
    proposal.e_signature_name = sign_data.e_signature_name
    proposal.e_signature_email = sign_data.e_signature_email
    proposal.signed_at = datetime.now(timezone.utc)
    proposal.ip_address = client_ip
    proposal.status = "signed"

    if proposal.quote_id:
        quote = db.scalar(select(Quote).where(Quote.id == proposal.quote_id, Quote.organization_id == proposal.organization_id))
        if quote:
            quote.status = "accepted"

    db.commit()
    db.refresh(proposal)
    return proposal


@observed(module="commerce", operation="payment_webhook", attributes={"provider": "generic"})
def process_payment_webhook(db: Session, org_id: str, provider: str, payload: dict) -> dict:
    """Process incoming payment webhook from Stripe, Razorpay, or external processor."""
    if not settings.provider_simulation_active:
        raise HTTPException(404, "Simulated payment callbacks are disabled.")
    webhook_events.add(1, {"provider": provider or "unknown", "outcome": "received"})
    external_id = payload.get("id") or payload.get("payment_intent") or payload.get("razorpay_payment_id")
    event_type = payload.get("type") or payload.get("event") or "payment.succeeded"

    # Match payment link or invoice
    invoice = None
    if "invoice_id" in payload:
        invoice = db.scalar(select(Invoice).where(Invoice.id == payload["invoice_id"], Invoice.organization_id == org_id))
    elif external_id:
        link = db.scalar(select(PaymentLink).where(PaymentLink.external_id == external_id, PaymentLink.organization_id == org_id))
        if link and link.invoice_id:
            invoice = db.scalar(select(Invoice).where(Invoice.id == link.invoice_id, Invoice.organization_id == org_id))
            link.status = "paid"

    if invoice and invoice.status != "paid":
        invoice.status = "paid"
        invoice.paid_at = datetime.now(timezone.utc)
        invoice.payment_method = provider
        if invoice.quote_id:
            quote = db.scalar(select(Quote).where(Quote.id == invoice.quote_id, Quote.organization_id == org_id))
            if quote:
                quote.status = "paid"
        db.commit()
        return {"received": True, "event": event_type, "status": "processed", "invoice_id": invoice.id}

    return {"received": True, "event": event_type, "status": "ignored"}


# --- Dedicated Razorpay Gateway Operations ---

def get_tenant_razorpay_service(db: Session, org_id: str) -> RazorpayService:
    """Instantiates a RazorpayService using tenant BYO credentials or env fallback."""
    creds = get_tenant_credential(db, org_id, "razorpay")
    key_id = creds.get("key_id", "")
    key_secret = creds.get("key_secret", "")
    return RazorpayService(key_id=key_id, key_secret=key_secret)


def create_razorpay_order(
    db: Session,
    org_id: str,
    data: RazorpayOrderRequest,
) -> RazorpayOrderResponse:
    """Creates a Razorpay order in paise for an invoice, quote, or arbitrary CPQ transaction."""
    if data.invoice_id and data.quote_id:
        raise HTTPException(422, "Choose an invoice or a quote.")
    rzp = get_tenant_razorpay_service(db, org_id)

    notes = dict(data.notes or {})
    for key in ("invoice_id", "quote_id", "organization_id", "plan_code", "type"):
        notes.pop(key, None)
    notes["org_id"] = org_id
    notes["type"] = "commerce"

    receipt = data.receipt
    amount_inr = data.amount
    currency = data.currency or "INR"

    if data.invoice_id:
        invoice = db.scalar(
            select(Invoice).where(Invoice.id == data.invoice_id, Invoice.organization_id == org_id)
        )
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        notes["invoice_id"] = invoice.id
        notes["invoice_number"] = invoice.invoice_number
        notes["customer_name"] = invoice.customer_name
        if not receipt:
            receipt = invoice.invoice_number
        currency = invoice.currency or currency
        amount_inr = float(invoice.total_amount)

    if data.quote_id:
        quote = db.scalar(
            select(Quote).where(Quote.id == data.quote_id, Quote.organization_id == org_id)
        )
        if not quote:
            raise HTTPException(status_code=404, detail="Quote not found.")
        notes["quote_id"] = quote.id
        notes["quote_number"] = quote.quote_number
        notes["customer_name"] = quote.customer_name
        if not receipt:
            receipt = quote.quote_number
        currency = quote.currency or currency
        amount_inr = float(quote.total_amount)

    order = rzp.create_order(
        amount_inr=amount_inr,
        receipt=receipt,
        notes=notes,
        currency=currency,
    )

    return RazorpayOrderResponse(
        order_id=order["id"],
        amount=order["amount"],
        currency=order["currency"],
        receipt=order.get("receipt"),
        status=order["status"],
        key_id=rzp.key_id or "rzp_test_placeholder",
        is_simulated=not rzp.is_configured,
        invoice_id=data.invoice_id,
        quote_id=data.quote_id,
        notes=order.get("notes"),
    )


@observed(module="commerce", operation="verify_payment", attributes={"provider": "razorpay"})
def verify_razorpay_payment(
    db: Session,
    org_id: str,
    data: RazorpayPaymentVerifyRequest,
) -> RazorpayPaymentVerifyResponse:
    """Verifies Razorpay HMAC signature and reconciles the invoice, quote, and CRM lead timeline."""
    rzp = get_tenant_razorpay_service(db, org_id)

    is_valid = rzp.verify_payment_signature(
        order_id=data.razorpay_order_id,
        payment_id=data.razorpay_payment_id,
        signature=data.razorpay_signature,
    )
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Razorpay payment signature.",
        )

    settled_amount = None
    invoice = None
    quote = None

    if data.invoice_id and data.quote_id:
        raise HTTPException(422, "Choose an invoice or a quote.")
    if not (data.invoice_id or data.quote_id):
        raise HTTPException(422, "Choose the invoice or quote being settled.")

    if data.invoice_id:
        invoice = db.scalar(
            select(Invoice).where(Invoice.id == data.invoice_id, Invoice.organization_id == org_id).with_for_update()
        )
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found.")

        rzp.require_captured_payment(
            data.razorpay_order_id, data.razorpay_payment_id,
            {"org_id": org_id, "invoice_id": invoice.id, "type": "commerce"},
            minor_units(invoice.total_amount, invoice.currency or "INR"), invoice.currency or "INR",
        )
        if invoice.status == "paid":
            raise HTTPException(409, "Invoice is already paid.")
        invoice.status = "paid"
        invoice.paid_at = datetime.now(timezone.utc)
        invoice.payment_method = "razorpay" if rzp.is_configured else "razorpay_simulated"
        settled_amount = invoice.total_amount

        if invoice.quote_id:
            quote = db.scalar(
                select(Quote).where(Quote.id == invoice.quote_id, Quote.organization_id == org_id)
            )
            if quote:
                quote.status = "paid"

        lead_id = quote.lead_id if quote else None
        deal_id = invoice.deal_id or (quote.deal_id if quote else None)

        activity = Activity(
            organization_id=org_id,
            lead_id=lead_id,
            opportunity_id=deal_id,
            activity_type="system",
            subject=f"Razorpay Payment Received ({invoice.invoice_number})",
            body=(
                f"Razorpay Payment ID {data.razorpay_payment_id} verified for "
                f"{invoice.currency} {invoice.total_amount:.2f} (Order: {data.razorpay_order_id})."
            ),
            occurred_at=datetime.now(timezone.utc),
        )
        db.add(activity)

    elif data.quote_id:
        quote = db.scalar(
            select(Quote).where(Quote.id == data.quote_id, Quote.organization_id == org_id)
        )
        if not quote:
            raise HTTPException(status_code=404, detail="Quote not found.")
        rzp.require_captured_payment(
            data.razorpay_order_id, data.razorpay_payment_id,
            {"org_id": org_id, "quote_id": quote.id, "type": "commerce"},
            minor_units(quote.total_amount, quote.currency or "INR"), quote.currency or "INR",
        )
        if quote.status == "paid":
            raise HTTPException(409, "Quote is already paid.")
        quote.status = "paid"
        settled_amount = quote.total_amount

        activity = Activity(
            organization_id=org_id,
            lead_id=quote.lead_id,
            opportunity_id=quote.deal_id,
            activity_type="system",
            subject=f"Razorpay Payment Received ({quote.quote_number})",
            body=(
                f"Razorpay Payment ID {data.razorpay_payment_id} verified for "
                f"{quote.currency} {quote.total_amount:.2f} (Order: {data.razorpay_order_id})."
            ),
            occurred_at=datetime.now(timezone.utc),
        )
        db.add(activity)

    # Reconcile any associated PaymentLink
    links = db.scalars(
        select(PaymentLink).where(
            PaymentLink.organization_id == org_id,
            (PaymentLink.external_id == data.razorpay_order_id)
            | (PaymentLink.invoice_id == data.invoice_id if data.invoice_id else False),
        )
    ).all()
    for lk in links:
        lk.status = "completed"

    db.commit()
    payment_events.add(1, {"provider": "razorpay", "outcome": "verified"})

    return RazorpayPaymentVerifyResponse(
        success=True,
        message="Payment successfully verified and invoice settled via Razorpay.",
        invoice_id=data.invoice_id,
        quote_id=data.quote_id,
        payment_id=data.razorpay_payment_id,
        order_id=data.razorpay_order_id,
        status="paid",
        amount=settled_amount,
    )


def create_razorpay_payment_link(
    db: Session,
    org_id: str,
    data: RazorpayPaymentLinkRequest,
) -> RazorpayPaymentLinkDetailResponse:
    """Generates a dynamic Razorpay payment link with UPI, QR, SMS, WhatsApp notify and records it."""
    rzp = get_tenant_razorpay_service(db, org_id)

    if data.invoice_id and data.quote_id:
        raise HTTPException(422, "Choose an invoice or a quote.")
    ref_id = data.reference_id
    amount = data.amount
    notes = {key: value for key, value in (data.notes or {}).items()
             if key not in {"invoice_id", "quote_id", "organization_id", "plan_code", "type"}}
    notes.update(org_id=org_id, type="commerce")
    if data.invoice_id:
        invoice = db.scalar(select(Invoice).where(Invoice.id == data.invoice_id, Invoice.organization_id == org_id))
        if not invoice:
            raise HTTPException(404, "Invoice not found.")
        if invoice.currency.upper() != "INR" or invoice.status == "paid":
            raise HTTPException(409, "Choose an unpaid INR invoice for this link.")
        amount = float(invoice.total_amount)
        ref_id = ref_id or invoice.invoice_number
        notes["invoice_id"] = invoice.id
    if data.quote_id:
        quote = db.scalar(select(Quote).where(Quote.id == data.quote_id, Quote.organization_id == org_id))
        if not quote:
            raise HTTPException(404, "Quote not found.")
        if quote.currency.upper() != "INR" or quote.status == "paid":
            raise HTTPException(409, "Choose an unpaid INR quote for this link.")
        amount = float(quote.total_amount)
        notes["quote_id"] = quote.id

    plink_res = rzp.create_payment_link(
        amount_inr=amount,
        customer_name=data.customer_name,
        customer_email=data.customer_email,
        customer_phone=data.customer_phone,
        description=data.description,
        reference_id=ref_id,
        notes=notes,
    )

    # Persist in payment links table
    link = PaymentLink(
        organization_id=org_id,
        invoice_id=data.invoice_id,
        quote_id=data.quote_id,
        provider="razorpay",
        payment_url=plink_res["short_url"],
        amount=amount,
        currency="INR",
        status="active",
        external_id=plink_res["link_id"],
    )
    db.add(link)
    db.commit()
    db.refresh(link)

    return RazorpayPaymentLinkDetailResponse(
        link_id=plink_res["link_id"],
        short_url=plink_res["short_url"],
        status=plink_res["status"],
        amount=amount,
        reference_id=plink_res["reference_id"],
        invoice_id=data.invoice_id,
        quote_id=data.quote_id,
    )


def create_razorpay_subscription(
    db: Session,
    org_id: str,
    data: RazorpaySubscriptionRequest,
) -> RazorpaySubscriptionResponse:
    """Creates a Razorpay recurring subscription plan and client mandate link."""
    rzp = get_tenant_razorpay_service(db, org_id)

    notes = dict(data.notes or {})
    notes["org_id"] = org_id

    plan = rzp.create_subscription_plan(
        name=data.plan_name,
        amount_inr=data.amount,
        period=data.period,
        interval=data.interval,
        notes=notes,
    )

    sub = rzp.create_subscription(
        plan_id=plan["id"],
        total_count=data.total_count,
        notes=notes,
    )

    return RazorpaySubscriptionResponse(
        subscription_id=sub["id"],
        plan_id=plan["id"],
        status=sub.get("status", "active"),
        total_count=data.total_count,
        short_url=sub.get("short_url"),
        plan_name=data.plan_name,
        amount=data.amount,
    )


def process_razorpay_refund(
    db: Session,
    org_id: str,
    data: RazorpayRefundRequest,
) -> RazorpayRefundResponse:
    """Refunds a settled Razorpay transaction and annotates the invoice."""
    rzp = get_tenant_razorpay_service(db, org_id)

    refund = rzp.create_refund(
        payment_id=data.payment_id,
        amount_inr=data.amount,
        notes=data.notes,
    )

    if data.invoice_id:
        invoice = db.scalar(
            select(Invoice).where(Invoice.id == data.invoice_id, Invoice.organization_id == org_id)
        )
        if invoice:
            refund_note = f"[Refunded: {refund.get('currency', 'INR')} {data.amount or invoice.total_amount} (ID: {refund['id']})]"
            invoice.notes = f"{invoice.notes or ''}\n{refund_note}".strip()
            db.commit()

    return RazorpayRefundResponse(
        refund_id=refund["id"],
        payment_id=data.payment_id,
        amount=data.amount or 0.0,
        currency=refund.get("currency", "INR"),
        status=refund.get("status", "processed"),
    )


def process_razorpay_webhook_event(
    db: Session,
    body_bytes: bytes,
    signature_header: str,
    org_id: str | None = None,
) -> dict:
    """Verifies X-Razorpay-Signature and auto-settles invoices or handles subscription events."""
    try:
        payload = json.loads(body_bytes.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload in webhook.")

    # Determine tenant: from param, or payload notes
    event_data = payload.get("payload", {})
    payment_entity = event_data.get("payment", {}).get("entity", {})
    order_entity = event_data.get("order", {}).get("entity", {})
    sub_entity = event_data.get("subscription", {}).get("entity", {})

    notes = payment_entity.get("notes") or order_entity.get("notes") or sub_entity.get("notes") or {}
    tenant_org_id = org_id or notes.get("org_id") or notes.get("organization_id")

    if not tenant_org_id:
        raise HTTPException(400, "Razorpay webhook workspace is required.")
    if org_id and any(notes.get(key) not in (None, org_id) for key in ("org_id", "organization_id")):
        raise HTTPException(400, "Razorpay webhook workspace mismatch.")
    creds = get_tenant_credential(db, tenant_org_id, "razorpay")
    webhook_secret = creds.get("webhook_secret", "")
    rzp = RazorpayService(creds.get("key_id", ""), creds.get("key_secret", ""))
    if not rzp.verify_webhook_signature(body_bytes, signature_header, webhook_secret):
        raise HTTPException(400, "Invalid Razorpay webhook signature.")

    event_type = payload.get("event")
    invoice_id = notes.get("invoice_id")
    if event_type not in ("payment.captured", "order.paid") or not invoice_id:
        return {"received": True, "event": event_type, "status": "ignored"}
    invoice = db.scalar(select(Invoice).where(
        Invoice.id == invoice_id, Invoice.organization_id == tenant_org_id,
    ).with_for_update())
    if not invoice:
        return {"received": True, "event": event_type, "status": "ignored"}

    payment_id = payment_entity.get("id")
    order_id = payment_entity.get("order_id")
    if payment_entity.get("status") != "captured" or not payment_id or not order_id:
        return {"received": True, "event": event_type, "status": "ignored"}
    if not rzp.is_configured:
        raise HTTPException(503, "A verified Razorpay workspace connection is required for settlement.")
    if invoice.status != "paid":
        rzp.require_captured_payment(
            order_id, payment_id,
            {"org_id": tenant_org_id, "invoice_id": invoice.id, "type": "commerce"},
            minor_units(invoice.total_amount, invoice.currency or "INR"), invoice.currency or "INR",
        )
        invoice.status = "paid"
        invoice.paid_at = datetime.now(timezone.utc)
        invoice.payment_method = "razorpay"
        if invoice.quote_id:
            quote = db.scalar(select(Quote).where(
                Quote.id == invoice.quote_id, Quote.organization_id == tenant_org_id,
            ))
            if quote:
                quote.status = "paid"
        db.commit()
    return {
        "received": True, "event": event_type, "status": "processed",
        "invoice_id": invoice.id, "payment_id": payment_id,
    }


# --- Invoice sharing, e-signature acceptance & PDF documents ---

def _record_invoice_event(
    db: Session,
    invoice: Invoice,
    event_type: str,
    actor_label: str | None = None,
    ip_address: str | None = None,
    detail: dict | None = None,
) -> None:
    from app.commerce.models import InvoiceDocumentEvent

    db.add(InvoiceDocumentEvent(
        organization_id=invoice.organization_id,
        invoice_id=invoice.id,
        event_type=event_type,
        actor_label=actor_label,
        ip_address=ip_address,
        detail_json=detail,
    ))


def _invoice_document_hash(invoice: Invoice) -> str:
    """SHA-256 over the canonical invoice content captured at signing time."""
    import hashlib

    canonical = "|".join([
        invoice.organization_id or "",
        invoice.invoice_number or "",
        invoice.customer_name or "",
        invoice.customer_email or "",
        f"{float(invoice.amount or 0):.2f}",
        f"{float(invoice.tax_amount or 0):.2f}",
        f"{float(invoice.total_amount or 0):.2f}",
        invoice.currency or "",
        invoice.status or "",
        str(invoice.due_date or ""),
        invoice.notes or "",
    ])
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@observed(module="commerce", operation="share_invoice")
def share_invoice(db: Session, org_id: str, invoice_id: str, actor: str | None = None) -> dict:
    invoice = db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.organization_id == org_id)
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    if invoice.status == "cancelled":
        raise HTTPException(status_code=400, detail="Cancelled invoices cannot be shared.")
    if not invoice.share_token:
        invoice.share_token = secrets.token_urlsafe(24)
    _record_invoice_event(db, invoice, "shared", actor_label=actor)
    db.commit()
    return {
        "invoice_id": invoice.id,
        "share_token": invoice.share_token,
        "share_path": f"/invoice/{invoice.share_token}",
    }


def _get_invoice_by_token(db: Session, token: str) -> Invoice:
    invoice = db.scalar(select(Invoice).where(Invoice.share_token == token))
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice link is invalid or has been revoked.")
    return invoice


def _public_invoice_payload(db: Session, invoice: Invoice) -> dict:
    from app.auth.models import Organization

    org = db.get(Organization, invoice.organization_id)
    payment_url = None
    link = db.scalar(
        select(PaymentLink)
        .where(PaymentLink.invoice_id == invoice.id, PaymentLink.status == "active")
        .order_by(PaymentLink.created_at.desc())
    )
    if link:
        payment_url = link.payment_url if link.payment_url.startswith("http") else None
    return {
        "invoice_number": invoice.invoice_number,
        "customer_name": invoice.customer_name,
        "customer_email": invoice.customer_email,
        "amount": invoice.amount,
        "tax_amount": invoice.tax_amount,
        "total_amount": invoice.total_amount,
        "currency": invoice.currency,
        "status": invoice.status,
        "due_date": invoice.due_date,
        "notes": invoice.notes,
        "issued_at": invoice.created_at,
        "organization_name": org.name if org else "",
        "is_signed": bool(invoice.signed_at),
        "signature_name": invoice.signature_name,
        "signature_email": invoice.signature_email,
        "signed_at": invoice.signed_at,
        "signature_hash": invoice.signature_hash,
        "payment_url": payment_url,
    }


def get_public_invoice(db: Session, token: str, client_ip: str | None = None) -> dict:
    invoice = _get_invoice_by_token(db, token)
    _record_invoice_event(db, invoice, "viewed", ip_address=client_ip)
    db.commit()
    return _public_invoice_payload(db, invoice)


@observed(module="commerce", operation="sign_invoice")
def sign_public_invoice(
    db: Session,
    token: str,
    signature_name: str,
    signature_email: str,
    consent: bool,
    client_ip: str | None = None,
) -> dict:
    invoice = _get_invoice_by_token(db, token)
    if invoice.status == "cancelled":
        raise HTTPException(status_code=400, detail="This invoice has been cancelled.")
    if not consent:
        raise HTTPException(status_code=400, detail="Consent is required to sign this invoice.")
    if invoice.signed_at:
        return _public_invoice_payload(db, invoice)

    invoice.signature_name = signature_name.strip()
    invoice.signature_email = signature_email.strip().lower()
    invoice.signature_consent = True
    invoice.signature_method = "typed_name_consent"
    invoice.signed_at = datetime.now(timezone.utc)
    invoice.signature_ip = client_ip
    invoice.signature_hash = _invoice_document_hash(invoice)
    _record_invoice_event(
        db, invoice, "signed",
        actor_label=invoice.signature_name,
        ip_address=client_ip,
        detail={"signature_hash": invoice.signature_hash, "method": invoice.signature_method},
    )
    db.commit()
    return _public_invoice_payload(db, invoice)


def render_invoice_pdf(db: Session, invoice: Invoice) -> bytes:
    """Renders a printable invoice PDF with signature block and verification hash."""
    from io import BytesIO

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from app.auth.models import Organization

    org = db.get(Organization, invoice.organization_id)
    org_name = org.name if org else ""

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("title", parent=styles["Title"], fontSize=20, textColor=colors.HexColor("#0f172a"))
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#334155"))
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=8, leading=10, textColor=colors.HexColor("#64748b"))

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    story = []

    story.append(Paragraph(org_name or "Invoice", title_style))
    story.append(Paragraph("TAX INVOICE", h2))
    story.append(Spacer(1, 6 * mm))

    meta = Table([
        ["Invoice Number", invoice.invoice_number, "Status", (invoice.status or "").upper()],
        ["Issued", str(invoice.created_at.date() if invoice.created_at else ""), "Due Date", str(invoice.due_date or "-")],
        ["Bill To", invoice.customer_name, "Email", invoice.customer_email],
    ], colWidths=[28 * mm, 62 * mm, 24 * mm, 58 * mm])
    meta.setStyle(TableStyle([
        ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 9),
        ("FONT", (2, 0), (2, -1), "Helvetica-Bold", 9),
        ("FONT", (1, 0), (1, -1), "Helvetica", 9),
        ("FONT", (3, 0), (3, -1), "Helvetica", 9),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0f172a")),
        ("LINEBELOW", (0, 0), (-1, -2), 0.5, colors.HexColor("#e2e8f0")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(meta)
    story.append(Spacer(1, 8 * mm))

    totals = Table([
        ["Subtotal", f"{invoice.currency} {float(invoice.amount or 0):,.2f}"],
        ["Tax", f"{invoice.currency} {float(invoice.tax_amount or 0):,.2f}"],
        ["Total", f"{invoice.currency} {float(invoice.total_amount or 0):,.2f}"],
    ], colWidths=[40 * mm, 40 * mm])
    totals.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -2), "Helvetica", 10),
        ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 12),
        ("TEXTCOLOR", (0, -1), (-1, -1), colors.HexColor("#0f172a")),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, -1), (-1, -1), 1, colors.HexColor("#0f172a")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(totals)

    if invoice.notes:
        story.append(Spacer(1, 6 * mm))
        story.append(Paragraph("Notes", h2))
        story.append(Paragraph(invoice.notes.replace("\n", "<br/>"), body))

    if invoice.signed_at:
        story.append(Spacer(1, 10 * mm))
        story.append(Paragraph("Customer Acceptance", h2))
        sig_lines = [
            f"Signed by: {invoice.signature_name}",
            f"Email: {invoice.signature_email}",
            f"Signed at (UTC): {invoice.signed_at.isoformat()}",
        ]
        if invoice.signature_ip:
            sig_lines.append(f"IP address: {invoice.signature_ip}")
        if invoice.signature_hash:
            sig_lines.append(f"Document hash (SHA-256): {invoice.signature_hash}")
        sig_lines.append("Method: typed-name consent captured via the shared invoice link.")
        story.append(Paragraph("<br/>".join(sig_lines), body))
    else:
        story.append(Spacer(1, 10 * mm))
        story.append(Paragraph("This invoice has not been signed yet.", small))

    story.append(Spacer(1, 12 * mm))
    story.append(Paragraph(
        "This is a computer-generated invoice. Verify authenticity using the document hash "
        "and signature details above.", small,
    ))

    doc.build(story)
    return buf.getvalue()
