from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.database import get_db
from app.commerce.schemas import (
    ProductCreate,
    ProductResponse,
    QuoteCreate,
    QuoteResponse,
    ProposalCreate,
    ProposalSign,
    ProposalResponse,
    InvoiceCreate,
    InvoiceResponse,
    InvoiceShareResponse,
    InvoiceSignRequest,
    PublicInvoiceResponse,
    PaymentLinkCreate,
    PaymentLinkResponse,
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
from app.commerce import service

router = APIRouter(prefix="/commerce", tags=["Commerce & CPQ"])


# --- Products Catalogue ---
@router.get("/products", response_model=list[ProductResponse])
def get_products(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.list_products(db, tenant.organization_id)


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    data: ProductCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.create_product(db, tenant.organization_id, data)


# --- CPQ Quotes ---
@router.get("/quotes", response_model=list[QuoteResponse])
def get_quotes(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.list_quotes(db, tenant.organization_id)


@router.post("/quotes", response_model=QuoteResponse, status_code=status.HTTP_201_CREATED)
def create_quote(
    data: QuoteCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.create_quote(db, tenant.organization_id, tenant.user_id, data)


@router.post("/quotes/{quote_id}/status", response_model=QuoteResponse)
def update_quote_status(
    quote_id: str,
    new_status: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.update_quote_status(db, tenant.organization_id, quote_id, new_status)


# --- Proposals & Contracts ---
@router.post("/proposals", response_model=ProposalResponse, status_code=status.HTTP_201_CREATED)
def create_proposal(
    data: ProposalCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.create_proposal(db, tenant.organization_id, data)


@router.post("/proposals/{proposal_id}/sign", response_model=ProposalResponse)
def sign_proposal(
    proposal_id: str,
    sign_data: ProposalSign,
    request: Request,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    client_ip = request.client.host if request.client else None
    return service.sign_proposal(db, tenant.organization_id, proposal_id, sign_data, client_ip)


# --- Invoices ---
@router.get("/invoices", response_model=list[InvoiceResponse])
def get_invoices(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return service.list_invoices(db, tenant.organization_id)


@router.post("/invoices", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
def create_invoice(
    data: InvoiceCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.create_invoice(db, tenant.organization_id, data)


@router.post("/invoices/{invoice_id}/pay", response_model=InvoiceResponse)
def pay_invoice(
    invoice_id: str,
    payment_method: str = "card",
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    return service.mark_invoice_paid(db, tenant.organization_id, invoice_id, payment_method)


@router.post("/invoices/{invoice_id}/verify-payment", response_model=InvoiceResponse)
def verify_invoice_payment(
    invoice_id: str,
    payload: dict,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Independently validates tenant, order, currency, amount, and gateway status before marking paid."""
    from app.commerce.models import Invoice

    inv = db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.organization_id == tenant.organization_id)
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    try:
        verification = RazorpayPaymentVerifyRequest(
            razorpay_order_id=payload.get("razorpay_order_id"),
            razorpay_payment_id=payload.get("razorpay_payment_id"),
            razorpay_signature=payload.get("razorpay_signature"),
            invoice_id=invoice_id,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail="Razorpay order, payment ID, and signature are required.") from exc

    service.verify_razorpay_payment(db, tenant.organization_id, verification)
    db.refresh(inv)
    return inv


@router.post("/invoices/{invoice_id}/share", response_model=InvoiceShareResponse)
def share_invoice_link(
    invoice_id: str,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Generates (or returns) the public share link for an invoice."""
    return service.share_invoice(db, tenant.organization_id, invoice_id, actor=tenant.user_id)


@router.get("/invoices/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Downloads the invoice as a PDF for workspace members."""
    from app.commerce.models import Invoice

    invoice = db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.organization_id == tenant.organization_id)
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    pdf_bytes = service.render_invoice_pdf(db, invoice)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{invoice.invoice_number}.pdf"'},
    )


@router.get("/ar-aging")
def get_ar_aging_report(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Accounts Receivable aging breakdown for unpaid/overdue invoices."""
    from datetime import datetime, timezone
    from app.commerce.models import Invoice

    unpaid = db.scalars(
        select(Invoice).where(
            Invoice.organization_id == tenant.organization_id,
            Invoice.status.in_(["sent", "overdue", "draft"]),
        )
    ).all()
    now_dt = datetime.now(timezone.utc)
    buckets = {"current": 0.0, "1_30_days": 0.0, "31_60_days": 0.0, "61_90_days": 0.0, "90_plus_days": 0.0}

    for inv in unpaid:
        amt = float(inv.amount or 0)
        if not inv.due_date:
            buckets["current"] += amt
            continue
        due = inv.due_date if inv.due_date.tzinfo else inv.due_date.replace(tzinfo=timezone.utc)
        days_past = (now_dt - due).days
        if days_past <= 0:
            buckets["current"] += amt
        elif days_past <= 30:
            buckets["1_30_days"] += amt
        elif days_past <= 60:
            buckets["31_60_days"] += amt
        elif days_past <= 90:
            buckets["61_90_days"] += amt
        else:
            buckets["90_plus_days"] += amt

    return {
        "currency": "INR",
        "unpaid_count": len(unpaid),
        "total_outstanding": round(sum(buckets.values()), 2),
        "buckets": {k: round(v, 2) for k, v in buckets.items()},
    }


# --- Payment Links ---
@router.post("/payment-links", response_model=PaymentLinkResponse, status_code=status.HTTP_201_CREATED)
def create_payment_link(
    data: PaymentLinkCreate,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    return service.create_payment_link(db, tenant.organization_id, data)


# --- Public Client E-Signature & Document Portal ---
@router.get("/public/proposals/{proposal_id}", response_model=ProposalResponse)
def get_public_proposal(
    proposal_id: str,
    db: Session = Depends(get_db),
):
    """Public client view for reviewing proposals without a GTM CRM login."""
    return service.get_public_proposal(db, proposal_id)


@router.post("/public/proposals/{proposal_id}/sign", response_model=ProposalResponse)
def public_sign_proposal(
    proposal_id: str,
    sign_data: ProposalSign,
    request: Request,
    db: Session = Depends(get_db),
):
    """Public client electronic signature on proposals and contracts."""
    client_ip = request.client.host if request.client else None
    return service.public_sign_proposal(db, proposal_id, sign_data, client_ip)


@router.get("/public/invoices/{token}", response_model=PublicInvoiceResponse)
def get_public_invoice(
    token: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """Public client view of a shared invoice (no login required)."""
    client_ip = request.client.host if request.client else None
    return service.get_public_invoice(db, token, client_ip)


@router.post("/public/invoices/{token}/sign", response_model=PublicInvoiceResponse)
def sign_public_invoice(
    token: str,
    sign_data: InvoiceSignRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Records the client's typed-name consent signature on a shared invoice."""
    client_ip = request.client.host if request.client else None
    return service.sign_public_invoice(
        db, token,
        signature_name=sign_data.signature_name,
        signature_email=sign_data.signature_email,
        consent=sign_data.consent,
        client_ip=client_ip,
    )


@router.get("/public/invoices/{token}/pdf")
def download_public_invoice_pdf(
    token: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """Downloads the shared invoice PDF (signed copy included when signed)."""
    from app.commerce.models import Invoice

    invoice = db.scalar(select(Invoice).where(Invoice.share_token == token))
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice link is invalid or has been revoked.")
    client_ip = request.client.host if request.client else None
    service._record_invoice_event(db, invoice, "downloaded", ip_address=client_ip)
    db.commit()
    pdf_bytes = service.render_invoice_pdf(db, invoice)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{invoice.invoice_number}.pdf"'},
    )


# --- Payment Webhooks (Stripe / Razorpay) ---
@router.post("/webhooks/{provider}")
async def handle_payment_webhook(
    provider: str,
    request: Request,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Processes development-only payment simulation events."""
    payload = await request.json()
    return service.process_payment_webhook(db, tenant.organization_id, provider, payload)


# --- Dedicated Razorpay Gateway API ---

@router.post("/razorpay/order", response_model=RazorpayOrderResponse, status_code=status.HTTP_201_CREATED)
def create_razorpay_order(
    data: RazorpayOrderRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Generates an official Razorpay order with rupee-to-paise conversion using tenant credentials."""
    return service.create_razorpay_order(db, tenant.organization_id, data)


@router.post("/razorpay/verify-payment", response_model=RazorpayPaymentVerifyResponse)
def verify_razorpay_payment(
    data: RazorpayPaymentVerifyRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Validates Razorpay HMAC signature, marks invoice paid, and logs CRM lead timeline event."""
    return service.verify_razorpay_payment(db, tenant.organization_id, data)


@router.post("/razorpay/payment-link", response_model=RazorpayPaymentLinkDetailResponse, status_code=status.HTTP_201_CREATED)
def create_razorpay_payment_link(
    data: RazorpayPaymentLinkRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Creates a hosted payment link (UPI, QR, Cards, SMS/WhatsApp notify) for an invoice or quote."""
    return service.create_razorpay_payment_link(db, tenant.organization_id, data)


@router.post("/razorpay/subscription", response_model=RazorpaySubscriptionResponse, status_code=status.HTTP_201_CREATED)
def create_razorpay_subscription(
    data: RazorpaySubscriptionRequest,
    tenant: TenantContext = Depends(require_role("rep")),
    db: Session = Depends(get_db),
):
    """Sets up a recurring subscription mandate plan and client authorization link for retainer billing."""
    return service.create_razorpay_subscription(db, tenant.organization_id, data)


@router.post("/razorpay/refund", response_model=RazorpayRefundResponse)
def process_razorpay_refund(
    data: RazorpayRefundRequest,
    tenant: TenantContext = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Refunds a settled Razorpay transaction (partial or full) and updates invoice audit log."""
    return service.process_razorpay_refund(db, tenant.organization_id, data)


@router.post("/razorpay/webhook")
async def handle_razorpay_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(None, alias="X-Razorpay-Signature"),
    org_id: str | None = Query(None),
    x_tenant_id: str | None = Header(None, alias="X-Tenant-Id"),
    db: Session = Depends(get_db),
):
    """Handles Razorpay webhook callbacks with signature verification and invoice auto-reconciliation."""
    body_bytes = await request.body()
    effective_org = org_id or x_tenant_id
    return service.process_razorpay_webhook_event(
        db,
        body_bytes=body_bytes,
        signature_header=x_razorpay_signature or "",
        org_id=effective_org,
    )


@router.post("/quotes/{quote_id}/approve-discount")
def approve_quote_discount(
    quote_id: str,
    payload: dict,
    tenant: TenantContext = Depends(require_role("manager")),
    db: Session = Depends(get_db),
):
    """Manager-gated discount threshold approval for CPQ quotes."""
    from app.commerce.models import Quote

    q = db.scalar(select(Quote).where(Quote.id == quote_id, Quote.organization_id == tenant.organization_id))
    if not q:
        raise HTTPException(status_code=404, detail="Quote not found.")
    discount_pct = float(payload.get("discount_pct") or 0.0)
    if discount_pct < 0 or discount_pct > 50:
        raise HTTPException(status_code=400, detail="Discount must be between 0% and 50%.")
    q.status = "approved"
    db.commit()
    return {"quote_id": q.id, "status": q.status, "approved_discount_pct": discount_pct, "approved_by": tenant.user_id}


@router.get("/exchange-rates")
def get_multi_currency_exchange_rates(
    base: str = "INR",
    tenant: TenantContext = Depends(get_tenant_context),
):
    """Multi-currency reference rates for CPQ & invoicing."""
    rates_vs_inr = {"INR": 1.0, "USD": 0.012, "EUR": 0.011, "GBP": 0.0095, "AED": 0.044, "SGD": 0.016}
    return {"base": base.upper(), "rates_vs_inr": rates_vs_inr}


