"""Razorpay Payment Gateway integration (Orders, Payment Links, Subscriptions, Signatures, Refunds)."""

import base64
import hashlib
import hmac
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import re

import httpx
from fastapi import HTTPException

from app.config import settings
from app.commerce.money import minor_units

logger = logging.getLogger(__name__)

RAZORPAY_API_BASE = "https://api.razorpay.com/v1"


class RazorpayService:
    """Robust Razorpay service supporting live API calls and developer simulation fallback."""

    def __init__(self, key_id: str, key_secret: str):
        self.key_id = (key_id or "").strip()
        self.key_secret = (key_secret or "").strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.key_id and self.key_secret and not self.key_id.startswith("rzp_test_placeholder"))

    def _get_auth_header(self) -> Dict[str, str]:
        token = base64.b64encode(f"{self.key_id}:{self.key_secret}".encode()).decode("utf-8")
        return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}

    def require_simulation(self) -> None:
        if self.is_configured:
            raise HTTPException(502, "Razorpay could not complete the operation.")
        if not settings.provider_simulation_active:
            raise HTTPException(503, "Razorpay is not configured.")

    def require_captured_payment(self, order_id: str, payment_id: str, notes: dict, amount: int, currency: str) -> None:
        if not self.is_configured:
            self.require_simulation()
            return
        if not re.fullmatch(r"order_[A-Za-z0-9]+", order_id) or not re.fullmatch(r"pay_[A-Za-z0-9]+", payment_id):
            raise HTTPException(400, "Invalid Razorpay identifiers.")
        try:
            with httpx.Client(timeout=15) as client:
                order = client.get(f"{RAZORPAY_API_BASE}/orders/{order_id}", headers=self._get_auth_header())
                payment = client.get(f"{RAZORPAY_API_BASE}/payments/{payment_id}", headers=self._get_auth_header())
                order.raise_for_status()
                payment.raise_for_status()
                order_data = order.json()
                payment_data = payment.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(502, "Razorpay payment verification is unavailable.") from exc
        if (
            not isinstance(order_data, dict)
            or not isinstance(payment_data, dict)
            or order_data.get("id") != order_id
            or payment_data.get("id") != payment_id
            or payment_data.get("order_id") != order_id
            or order_data.get("amount") != amount
            or order_data.get("currency") != currency.upper()
            or order_data.get("status") != "paid"
            or payment_data.get("status") != "captured"
            or payment_data.get("amount_refunded", 0) != 0
            or payment_data.get("amount") != amount
            or payment_data.get("currency") != currency.upper()
            or not isinstance(order_data.get("notes"), dict)
            or any(order_data["notes"].get(key) != value for key, value in notes.items())
        ):
            raise HTTPException(409, "This captured payment does not match the requested purchase.")

    def create_order(
        self,
        amount_inr: float,
        receipt: Optional[str] = None,
        notes: Optional[Dict[str, Any]] = None,
        currency: str = "INR",
    ) -> Dict[str, Any]:
        """Creates a Razorpay Order. Amount is converted to currency minor units."""
        amount_paise = minor_units(amount_inr, currency)
        receipt_id = receipt or f"rcpt_{uuid.uuid4().hex[:10]}"
        payload = {
            "amount": amount_paise,
            "currency": currency.upper(),
            "receipt": receipt_id,
            "notes": notes or {},
            "payment_capture": 1,
        }

        if self.is_configured:
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(
                        f"{RAZORPAY_API_BASE}/orders",
                        headers=self._get_auth_header(),
                        json=payload,
                    )
                    if resp.status_code in (200, 201):
                        return resp.json()
                    logger.warning("Razorpay order API failed with %s: %s", resp.status_code, resp.text)
            except Exception as exc:
                logger.error("Failed to connect to live Razorpay API: %s", exc)

        # Simulation fallback for development / partner sandbox
        self.require_simulation()
        simulated_order_id = f"order_{uuid.uuid4().hex[:14]}"
        return {
            "id": simulated_order_id,
            "entity": "order",
            "amount": amount_paise,
            "amount_paid": 0,
            "amount_due": amount_paise,
            "currency": currency.upper(),
            "receipt": receipt_id,
            "status": "created",
            "attempts": 0,
            "notes": notes or {},
            "created_at": int(datetime.now(timezone.utc).timestamp()),
        }

    def create_payment_link(
        self,
        amount_inr: float,
        customer_name: str,
        customer_email: str,
        customer_phone: Optional[str] = None,
        description: str = "Enterprise CPQ Invoice Payment",
        reference_id: Optional[str] = None,
        notes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Creates a hosted payment link (UPI, Netbanking, Credit Card, Wallets)."""
        amount_paise = minor_units(amount_inr, "INR")
        ref_id = reference_id or f"inv_{uuid.uuid4().hex[:8]}"
        payload = {
            "amount": amount_paise,
            "currency": "INR",
            "accept_partial": False,
            "description": description,
            "customer": {
                "name": customer_name,
                "email": customer_email,
                "contact": customer_phone or "+919876543210",
            },
            "notify": {"sms": True, "email": True, "whatsapp": True},
            "reminder_enable": True,
            "reference_id": ref_id,
            "notes": notes or {"company": "InsightPilots Enterprise"},
        }

        if self.is_configured:
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(
                        f"{RAZORPAY_API_BASE}/payment_links",
                        headers=self._get_auth_header(),
                        json=payload,
                    )
                    if resp.status_code in (200, 201):
                        data = resp.json()
                        return {
                            "link_id": data.get("id"),
                            "short_url": data.get("short_url"),
                            "status": data.get("status"),
                            "amount": amount_inr,
                            "reference_id": ref_id,
                        }
            except Exception as exc:
                logger.error("Razorpay payment link creation error: %s", exc)

        # Simulation fallback
        self.require_simulation()
        sim_id = f"plink_{uuid.uuid4().hex[:12]}"
        return {
            "link_id": sim_id,
            "short_url": f"https://rzp.io/i/{sim_id[:8]}",
            "status": "created",
            "amount": amount_inr,
            "reference_id": ref_id,
        }

    def create_customer(
        self,
        name: str,
        email: str,
        contact: Optional[str] = None,
        notes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Creates or registers a customer with Razorpay."""
        payload = {
            "name": name,
            "email": email,
            "contact": contact or "+919876543210",
            "notes": notes or {},
        }
        if self.is_configured:
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(
                        f"{RAZORPAY_API_BASE}/customers",
                        headers=self._get_auth_header(),
                        json=payload,
                    )
                    if resp.status_code in (200, 201):
                        return resp.json()
            except Exception as exc:
                logger.error("Razorpay customer creation failed: %s", exc)

        self.require_simulation()
        return {
            "id": f"cust_{uuid.uuid4().hex[:14]}",
            "name": name,
            "email": email,
            "contact": contact or "+919876543210",
            "entity": "customer",
            "created_at": int(datetime.now(timezone.utc).timestamp()),
        }

    def create_subscription_plan(
        self,
        name: str,
        amount_inr: float,
        period: str = "monthly",
        interval: int = 1,
        description: Optional[str] = None,
        notes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Creates a recurring subscription plan (daily, weekly, monthly, yearly)."""
        amount_paise = minor_units(amount_inr, "INR")
        rzp_period = period.lower()
        if rzp_period in ("month", "monthly"):
            rzp_period = "monthly"
        elif rzp_period in ("year", "yearly", "annual"):
            rzp_period = "yearly"
        elif rzp_period in ("week", "weekly"):
            rzp_period = "weekly"
        elif rzp_period in ("day", "daily"):
            rzp_period = "daily"
        else:
            rzp_period = "monthly"

        payload = {
            "period": rzp_period,
            "interval": max(1, interval),
            "item": {
                "name": name,
                "amount": amount_paise,
                "currency": "INR",
                "description": description or f"{name} Recurring Plan",
            },
            "notes": notes or {},
        }
        if self.is_configured:
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(
                        f"{RAZORPAY_API_BASE}/plans",
                        headers=self._get_auth_header(),
                        json=payload,
                    )
                    if resp.status_code in (200, 201):
                        return resp.json()
            except Exception as exc:
                logger.error("Razorpay plan creation error: %s", exc)

        self.require_simulation()
        return {
            "id": f"plan_{uuid.uuid4().hex[:14]}",
            "entity": "plan",
            "interval": max(1, interval),
            "period": rzp_period,
            "item": {
                "name": name,
                "amount": amount_paise,
                "currency": "INR",
                "description": description or f"{name} Recurring Plan",
            },
            "notes": notes or {},
            "created_at": int(datetime.now(timezone.utc).timestamp()),
        }

    def create_subscription(
        self,
        plan_id: str,
        total_count: int = 12,
        customer_notify: int = 1,
        quantity: int = 1,
        notes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Creates a recurring mandate subscription linked to a plan."""
        payload = {
            "plan_id": plan_id,
            "total_count": total_count,
            "quantity": quantity,
            "customer_notify": customer_notify,
            "notes": notes or {},
        }
        if self.is_configured:
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(
                        f"{RAZORPAY_API_BASE}/subscriptions",
                        headers=self._get_auth_header(),
                        json=payload,
                    )
                    if resp.status_code in (200, 201):
                        return resp.json()
            except Exception as exc:
                logger.error("Razorpay subscription creation failed: %s", exc)

        self.require_simulation()
        sub_id = f"sub_{uuid.uuid4().hex[:14]}"
        return {
            "id": sub_id,
            "entity": "subscription",
            "plan_id": plan_id,
            "status": "active",
            "current_start": int(datetime.now(timezone.utc).timestamp()),
            "current_end": int(datetime.now(timezone.utc).timestamp()) + 30 * 86400,
            "ended_at": None,
            "quantity": quantity,
            "notes": notes or {},
            "charge_at": int(datetime.now(timezone.utc).timestamp()) + 30 * 86400,
            "start_at": int(datetime.now(timezone.utc).timestamp()),
            "total_count": total_count,
            "paid_count": 0,
            "remaining_count": total_count,
            "short_url": f"https://rzp.io/i/{sub_id[:8]}",
            "has_scheduled_changes": False,
            "change_scheduled_at": None,
            "source": "api",
            "created_at": int(datetime.now(timezone.utc).timestamp()),
        }

    def create_refund(
        self,
        payment_id: str,
        amount_inr: Optional[float] = None,
        notes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Creates a full or partial refund for a settled payment."""
        payload: Dict[str, Any] = {"notes": notes or {}}
        if amount_inr is not None:
            payload["amount"] = minor_units(amount_inr, "INR")

        if self.is_configured:
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(
                        f"{RAZORPAY_API_BASE}/payments/{payment_id}/refund",
                        headers=self._get_auth_header(),
                        json=payload,
                    )
                    if resp.status_code in (200, 201):
                        return resp.json()
            except Exception as exc:
                logger.error("Razorpay refund error: %s", exc)

        self.require_simulation()
        ref_id = f"rfnd_{uuid.uuid4().hex[:14]}"
        return {
            "id": ref_id,
            "entity": "refund",
            "amount": payload.get("amount", 10000),
            "currency": "INR",
            "payment_id": payment_id,
            "notes": notes or {},
            "receipt": f"rcpt_{uuid.uuid4().hex[:8]}",
            "status": "processed",
            "created_at": int(datetime.now(timezone.utc).timestamp()),
        }

    def verify_payment_signature(self, order_id: str, payment_id: str, signature: str) -> bool:
        """Verifies Razorpay HMAC-SHA256 signature (order_id + '|' + payment_id)."""
        if not signature or not order_id or not payment_id:
            return False
        # If running in simulation mode, accept simulated signatures
        if not self.is_configured:
            return settings.provider_simulation_active and signature.startswith("sim_")
        secret = self.key_secret.encode("utf-8")
        data = f"{order_id}|{payment_id}".encode("utf-8")
        expected = hmac.new(secret, data, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)

    def generate_signature(self, order_id: str, payment_id: str) -> str:
        """Utility method to compute expected HMAC-SHA256 signature for testing or client verification."""
        secret = self.key_secret.encode("utf-8")
        data = f"{order_id}|{payment_id}".encode("utf-8")
        return hmac.new(secret, data, hashlib.sha256).hexdigest()

    def verify_webhook_signature(self, body_bytes: bytes, signature_header: str, webhook_secret: str) -> bool:
        """Verifies Razorpay webhook X-Razorpay-Signature."""
        if not signature_header or not webhook_secret:
            return False
        expected = hmac.new(webhook_secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature_header.strip())

    @staticmethod
    def generate_webhook_signature(body_bytes: bytes, webhook_secret: str) -> str:
        """Generates standard Razorpay webhook signature for testing and verification."""
        return hmac.new(webhook_secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
