from datetime import date, datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class ProductCreate(BaseModel):
    name: str = Field(..., max_length=160)
    sku: str = Field(..., max_length=64)
    category: str = "Service"
    description: str | None = None
    unit_price: float = 0.0
    currency: str = "USD"
    recurring_interval: str | None = None
    is_active: bool = True
    metadata_json: dict | None = None


class ProductResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    sku: str
    category: str
    description: str | None
    unit_price: float
    currency: str
    recurring_interval: str | None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class QuoteItemCreate(BaseModel):
    product_id: str | None = None
    description: str
    quantity: float = 1.0
    unit_price: float = 0.0
    discount_pct: float = 0.0


class QuoteItemResponse(BaseModel):
    id: str
    quote_id: str
    product_id: str | None
    description: str
    quantity: float
    unit_price: float
    discount_pct: float
    total_price: float
    position: int

    model_config = ConfigDict(from_attributes=True)


class QuoteCreate(BaseModel):
    title: str
    deal_id: str | None = None
    lead_id: str | None = None
    customer_name: str
    customer_email: str
    currency: str = "USD"
    tax_amount: float = 0.0
    notes: str | None = None
    terms: str | None = None
    expires_at: datetime | None = None
    items: list[QuoteItemCreate] = []


class QuoteResponse(BaseModel):
    id: str
    organization_id: str
    quote_number: str
    title: str
    deal_id: str | None
    lead_id: str | None
    customer_name: str
    customer_email: str
    subtotal: float
    discount_amount: float
    tax_amount: float
    total_amount: float
    currency: str
    status: str
    expires_at: datetime | None
    notes: str | None
    terms: str | None
    created_at: datetime
    items: list[QuoteItemResponse] = []

    model_config = ConfigDict(from_attributes=True)


class ProposalCreate(BaseModel):
    title: str
    quote_id: str | None = None
    deal_id: str | None = None
    content_html: str
    expires_at: datetime | None = None


class ProposalSign(BaseModel):
    e_signature_name: str
    e_signature_email: str


class ProposalResponse(BaseModel):
    id: str
    organization_id: str
    quote_id: str | None
    deal_id: str | None
    title: str
    status: str
    content_html: str
    e_signature_name: str | None
    e_signature_email: str | None
    signed_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvoiceCreate(BaseModel):
    quote_id: str | None = None
    deal_id: str | None = None
    customer_name: str
    customer_email: str
    amount: float
    tax_amount: float = 0.0
    currency: str = "USD"
    due_date: date | None = None
    notes: str | None = None


class InvoiceResponse(BaseModel):
    id: str
    organization_id: str
    invoice_number: str
    quote_id: str | None
    deal_id: str | None
    customer_name: str
    customer_email: str
    amount: float
    tax_amount: float
    total_amount: float
    currency: str
    status: str
    due_date: date | None
    paid_at: datetime | None
    payment_method: str | None
    notes: str | None
    share_token: str | None = None
    signature_name: str | None = None
    signature_email: str | None = None
    signature_consent: bool = False
    signature_method: str | None = None
    signed_at: datetime | None = None
    signature_hash: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvoiceSignRequest(BaseModel):
    signature_name: str = Field(min_length=2, max_length=160)
    signature_email: str = Field(min_length=3, max_length=160)
    consent: bool = False


class InvoiceShareResponse(BaseModel):
    invoice_id: str
    share_token: str
    share_path: str


class PublicInvoiceResponse(BaseModel):
    invoice_number: str
    customer_name: str
    customer_email: str
    amount: float
    tax_amount: float
    total_amount: float
    currency: str
    status: str
    due_date: date | None
    notes: str | None
    issued_at: datetime
    organization_name: str
    is_signed: bool
    signature_name: str | None = None
    signature_email: str | None = None
    signed_at: datetime | None = None
    signature_hash: str | None = None
    payment_url: str | None = None

    model_config = ConfigDict(from_attributes=True)


class PaymentLinkCreate(BaseModel):
    invoice_id: str | None = None
    quote_id: str | None = None
    provider: str = "mock"  # stripe, razorpay, mock
    amount: float
    currency: str = "USD"


class PaymentLinkResponse(BaseModel):
    id: str
    organization_id: str
    invoice_id: str | None
    quote_id: str | None
    provider: str
    payment_url: str
    amount: float
    currency: str
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Dedicated Razorpay Gateway Schemas ---
class RazorpayOrderRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount in currency units (e.g. INR)")
    currency: str = Field(default="INR", max_length=10)
    invoice_id: str | None = None
    quote_id: str | None = None
    receipt: str | None = None
    notes: dict[str, Any] | None = None


class RazorpayOrderResponse(BaseModel):
    order_id: str
    amount: int  # in paise
    currency: str
    receipt: str | None = None
    status: str
    key_id: str
    is_simulated: bool = False
    invoice_id: str | None = None
    quote_id: str | None = None
    notes: dict[str, Any] | None = None


class RazorpayPaymentVerifyRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    invoice_id: str | None = None
    quote_id: str | None = None


class RazorpayPaymentVerifyResponse(BaseModel):
    success: bool
    message: str
    invoice_id: str | None = None
    quote_id: str | None = None
    payment_id: str
    order_id: str
    status: str
    amount: float | None = None


class RazorpayPaymentLinkRequest(BaseModel):
    amount: float = Field(..., gt=0)
    customer_name: str
    customer_email: str
    customer_phone: str | None = None
    description: str = "Enterprise CPQ Invoice Payment"
    reference_id: str | None = None
    invoice_id: str | None = None
    quote_id: str | None = None
    notes: dict[str, Any] | None = None


class RazorpayPaymentLinkDetailResponse(BaseModel):
    link_id: str
    short_url: str
    status: str
    amount: float
    reference_id: str
    invoice_id: str | None = None
    quote_id: str | None = None


class RazorpaySubscriptionRequest(BaseModel):
    plan_name: str
    amount: float = Field(..., gt=0)
    period: str = "monthly"
    interval: int = 1
    total_count: int = 12
    customer_name: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    notes: dict[str, Any] | None = None


class RazorpaySubscriptionResponse(BaseModel):
    subscription_id: str
    plan_id: str
    status: str
    total_count: int
    short_url: str | None = None
    plan_name: str
    amount: float


class RazorpayRefundRequest(BaseModel):
    payment_id: str
    amount: float | None = None
    invoice_id: str | None = None
    notes: dict[str, Any] | None = None


class RazorpayRefundResponse(BaseModel):
    refund_id: str
    payment_id: str
    amount: float
    currency: str
    status: str

