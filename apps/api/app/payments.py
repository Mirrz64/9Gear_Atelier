"""Payment providers: Stripe (pounds) and Paystack (naira).

Both are called with plain HTTPS requests so there is no extra SDK to install. Each provider can:
  - start a hosted checkout and return its URL
  - look up whether a checkout was paid (used when the buyer returns to the app)
  - verify that a webhook really came from the provider
"""

import hashlib
import hmac
import os
import time
from dataclasses import dataclass
from typing import Protocol

import httpx


class PaymentError(RuntimeError):
    """The provider could not be reached or rejected the request."""


class NotConfigured(PaymentError):
    """The provider's secret key is missing."""


@dataclass
class Checkout:
    url: str
    provider_ref: str


@dataclass
class PaymentStatus:
    paid: bool
    amount_minor: int
    currency: str
    failed: bool = False


class Provider(Protocol):
    name: str
    currency: str

    def start(self, order: dict, email: str, success_url: str, cancel_url: str) -> Checkout: ...

    def status(self, order: dict) -> PaymentStatus: ...


def _secret(var: str) -> str:
    value = os.getenv(var, "").strip()
    if not value:
        raise NotConfigured(f"{var} is not set")
    return value


# ---------- Stripe ----------


class Stripe:
    name, currency = "stripe", "GBP"
    API = "https://api.stripe.com/v1"

    def _client(self) -> httpx.Client:
        return httpx.Client(auth=(_secret("STRIPE_SECRET_KEY"), ""), timeout=20)

    def start(self, order: dict, email: str, success_url: str, cancel_url: str) -> Checkout:
        data = {
            "mode": "payment",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "client_reference_id": order["id"],
            "metadata[order_id]": order["id"],
            "line_items[0][quantity]": "1",
            "line_items[0][price_data][currency]": order["currency"].lower(),
            "line_items[0][price_data][unit_amount]": str(order["amount_minor"]),
            "line_items[0][price_data][product_data][name]": f"{order['credits']} 9Gear Atelier credits",
        }
        if email and "@" in email and not email.endswith("@localhost"):
            data["customer_email"] = email
        try:
            with self._client() as c:
                r = c.post(f"{self.API}/checkout/sessions", data=data)
        except httpx.HTTPError as exc:
            raise PaymentError(f"Stripe could not be reached: {exc}") from exc
        if r.status_code >= 400:
            raise PaymentError(f"Stripe refused the checkout: {r.text[:300]}")
        body = r.json()
        return Checkout(url=body["url"], provider_ref=body["id"])

    def status(self, order: dict) -> PaymentStatus:
        if not order.get("provider_ref"):
            return PaymentStatus(False, 0, order["currency"])
        try:
            with self._client() as c:
                r = c.get(f"{self.API}/checkout/sessions/{order['provider_ref']}")
        except httpx.HTTPError as exc:
            raise PaymentError(f"Stripe could not be reached: {exc}") from exc
        if r.status_code >= 400:
            raise PaymentError(f"Stripe lookup failed: {r.text[:300]}")
        s = r.json()
        return PaymentStatus(
            paid=s.get("payment_status") == "paid",
            amount_minor=int(s.get("amount_total") or 0),
            currency=str(s.get("currency") or "").upper(),
            failed=s.get("status") == "expired",
        )


def verify_stripe_signature(payload: bytes, header: str, secret: str, tolerance: int = 300) -> bool:
    """Stripe signs '<timestamp>.<body>' with HMAC-SHA256 and sends 't=...,v1=...'."""
    try:
        parts = [p.split("=", 1) for p in header.split(",")]
        timestamp = next(v for k, v in parts if k == "t")
        signatures = [v for k, v in parts if k == "v1"]
    except (StopIteration, ValueError):
        return False
    if not signatures or abs(time.time() - int(timestamp)) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in signatures)


# ---------- Paystack ----------


class Paystack:
    name, currency = "paystack", "NGN"
    API = "https://api.paystack.co"

    def _client(self) -> httpx.Client:
        return httpx.Client(headers={"Authorization": f"Bearer {_secret('PAYSTACK_SECRET_KEY')}"}, timeout=20)

    def start(self, order: dict, email: str, success_url: str, cancel_url: str) -> Checkout:
        if not email or "@" not in email or email.endswith("@localhost"):
            raise PaymentError("Paystack needs a real email address. Sign in with your email to pay in naira.")
        payload = {
            "email": email,
            "amount": order["amount_minor"],  # kobo
            "currency": order["currency"],
            "reference": order["id"],
            "callback_url": success_url,
            "metadata": {"order_id": order["id"], "cancel_action": cancel_url},
        }
        try:
            with self._client() as c:
                r = c.post(f"{self.API}/transaction/initialize", json=payload)
        except httpx.HTTPError as exc:
            raise PaymentError(f"Paystack could not be reached: {exc}") from exc
        body = r.json() if r.content else {}
        if r.status_code >= 400 or not body.get("status"):
            raise PaymentError(f"Paystack refused the checkout: {body.get('message') or r.text[:300]}")
        return Checkout(url=body["data"]["authorization_url"], provider_ref=order["id"])

    def status(self, order: dict) -> PaymentStatus:
        try:
            with self._client() as c:
                r = c.get(f"{self.API}/transaction/verify/{order['id']}")
        except httpx.HTTPError as exc:
            raise PaymentError(f"Paystack could not be reached: {exc}") from exc
        body = r.json() if r.content else {}
        data = body.get("data") or {}
        if r.status_code == 404 or not body.get("status"):
            return PaymentStatus(False, 0, order["currency"])
        return PaymentStatus(
            paid=data.get("status") == "success",
            amount_minor=int(data.get("amount") or 0),
            currency=str(data.get("currency") or "").upper(),
            # "abandoned" only means the payment page was left without paying; it can still be paid
            failed=data.get("status") in {"failed", "reversed"},
        )


def verify_paystack_signature(payload: bytes, header: str, secret: str) -> bool:
    """Paystack signs the raw body with HMAC-SHA512 of your secret key."""
    if not header or not secret:
        return False
    expected = hmac.new(secret.encode(), payload, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, header)


PROVIDERS: dict[str, Provider] = {"stripe": Stripe(), "paystack": Paystack()}
