"""Buying credits: packs, checkout with Stripe (GBP) or Paystack (NGN), and payment confirmation.

Credits are added only when the provider confirms the payment, either when the buyer returns to
the app (POST /billing/orders/{id}/confirm) or through the provider's webhook, whichever comes
first. accounts.fulfil_order makes sure an order adds its credits once, at the price it was sold.
"""

import json
import logging
import os
import uuid
from typing import Callable

from fastapi import APIRouter, Body, Depends, HTTPException, Request

from app import accounts
from app.payments import (
    PROVIDERS, NotConfigured, PaymentError, Provider, verify_paystack_signature, verify_stripe_signature,
)

log = logging.getLogger("atelier.billing")

# Prices in normal money (pounds, naira). Override with ATELIER_PACKS in .env using the same shape.
DEFAULT_PACKS = [
    {"key": "starter", "name": "Starter", "credits": 50, "prices": {"GBP": 9, "NGN": 7500}},
    {"key": "studio", "name": "Studio", "credits": 150, "prices": {"GBP": 24, "NGN": 19500}},
    {"key": "pro", "name": "Pro", "credits": 400, "prices": {"GBP": 59, "NGN": 48000}},
]


def load_packs() -> list[dict]:
    raw = os.getenv("ATELIER_PACKS", "").strip()
    packs = json.loads(raw) if raw else DEFAULT_PACKS
    clean = []
    for p in packs:
        credits = int(p["credits"])
        prices = {cur.upper(): float(v) for cur, v in p["prices"].items() if float(v) > 0}
        if credits <= 0 or not prices:
            raise ValueError(f"Pack {p.get('key')} needs credits and at least one price")
        clean.append({"key": str(p["key"]), "name": str(p.get("name") or p["key"]), "credits": credits, "prices": prices})
    return clean


PACKS = load_packs()


def _minor(amount: float) -> int:
    return int(round(amount * 100))  # pence or kobo


def get_providers() -> dict[str, Provider]:
    return PROVIDERS


def _web_url() -> str:
    return os.getenv("ATELIER_WEB_URL", "http://localhost:3000").rstrip("/")


def _public_order(order: dict) -> dict:
    return {k: order[k] for k in ("id", "provider", "pack", "credits", "amount_minor", "currency", "status", "created_at")}


def build_router(*, signed_in: Callable) -> APIRouter:
    router = APIRouter(prefix="/billing", tags=["billing"])

    @router.get("/packs")
    def packs():
        return {
            "packs": PACKS,
            "providers": [{"key": p.name, "currency": p.currency} for p in PROVIDERS.values()],
        }

    @router.post("/checkout")
    def checkout(data: dict = Body(...), user=Depends(signed_in), providers=Depends(get_providers)):
        pack = next((p for p in PACKS if p["key"] == data.get("pack")), None)
        provider = providers.get(str(data.get("provider")))
        if pack is None or provider is None:
            raise HTTPException(422, "Choose a credit pack and a way to pay.")
        price = pack["prices"].get(provider.currency)
        if price is None:
            raise HTTPException(422, f"The {pack['name']} pack isn't sold in {provider.currency}.")

        order_id = uuid.uuid4().hex
        order = accounts.create_order(order_id, user.id, provider.name, pack["key"], pack["credits"],
                                      _minor(price), provider.currency)
        back = f"{_web_url()}/credits?order={order_id}"
        try:
            session = provider.start(order, user.email, success_url=back, cancel_url=f"{back}&cancelled=1")
        except NotConfigured as exc:
            accounts.mark_order(order_id, "failed")
            raise HTTPException(503, f"{provider.name.title()} isn't set up yet: {exc}") from exc
        except PaymentError as exc:
            accounts.mark_order(order_id, "failed")
            log.warning("Checkout failed for %s: %s", order_id, exc)
            raise HTTPException(502, str(exc) if "email" in str(exc) else "The payment page couldn't be opened. Please try again.") from exc
        accounts.set_provider_ref(order_id, session.provider_ref)
        return {"order_id": order_id, "url": session.url}

    @router.post("/orders/{order_id}/confirm")
    def confirm(order_id: str, user=Depends(signed_in), providers=Depends(get_providers)):
        """Called when the buyer comes back from checkout. Asks the provider directly, so it works
        even before webhooks are set up (for example on your laptop)."""
        order = accounts.get_order(order_id)
        if order is None or order["user_id"] != user.id:
            raise HTTPException(404, "Order not found")
        status = order["status"]
        if status == "pending":
            provider = providers.get(order["provider"])
            if provider is None:
                raise HTTPException(500, "Unknown payment provider on this order")
            try:
                result = provider.status(accounts.get_order(order_id))
            except PaymentError as exc:
                log.warning("Payment check failed for %s: %s", order_id, exc)
                raise HTTPException(502, "We couldn't check the payment yet. Please refresh in a moment.") from exc
            if result.paid:
                status = accounts.fulfil_order(order_id, result.amount_minor, result.currency)
            elif result.failed:
                accounts.mark_order(order_id, "failed")
                status = "failed"
        return {"order": _public_order(accounts.get_order(order_id)), "status": status,
                "credits": accounts.balance(user.id)}

    @router.get("/orders")
    def orders(user=Depends(signed_in)):
        return {"orders": [_public_order(o) for o in accounts.list_orders(user.id)]}

    # ---------- webhooks: the provider tells us directly, even if the buyer closes the tab ----------

    @router.post("/webhooks/stripe", include_in_schema=False)
    async def stripe_webhook(request: Request):
        secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
        raw = await request.body()
        if not secret or not verify_stripe_signature(raw, request.headers.get("stripe-signature", ""), secret):
            raise HTTPException(400, "Invalid signature")
        event = json.loads(raw)
        obj = (event.get("data") or {}).get("object") or {}
        order_id = obj.get("client_reference_id") or (obj.get("metadata") or {}).get("order_id")
        order = accounts.get_order(order_id) if order_id else None
        if order is None or order["provider"] != "stripe":
            return {"received": True}
        kind = event.get("type")
        if kind in {"checkout.session.completed", "checkout.session.async_payment_succeeded"} \
                and obj.get("payment_status") == "paid":
            accounts.fulfil_order(order_id, int(obj.get("amount_total") or 0), str(obj.get("currency") or ""))
        elif kind in {"checkout.session.expired", "checkout.session.async_payment_failed"}:
            accounts.mark_order(order_id, "failed")
        return {"received": True}

    @router.post("/webhooks/paystack", include_in_schema=False)
    async def paystack_webhook(request: Request):
        secret = os.getenv("PAYSTACK_SECRET_KEY", "")
        raw = await request.body()
        if not verify_paystack_signature(raw, request.headers.get("x-paystack-signature", ""), secret):
            raise HTTPException(400, "Invalid signature")
        event = json.loads(raw)
        data = event.get("data") or {}
        order = accounts.get_order(str(data.get("reference") or ""))
        if order is None or order["provider"] != "paystack":
            return {"received": True}
        if event.get("event") == "charge.success" and data.get("status") == "success":
            accounts.fulfil_order(order["id"], int(data.get("amount") or 0), str(data.get("currency") or ""))
        return {"received": True}

    return router
