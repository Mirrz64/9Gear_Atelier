"""Buying credits, with fake payment providers so no real money or network is involved."""

import hashlib
import hmac
import json
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app import accounts
from app.billing import PACKS, get_providers
from app.main import app
from app.payments import Checkout, NotConfigured, PaymentStatus


def auth(user_id, email):
    claims = {"sub": user_id, "email": email, "aud": "authenticated", "exp": int(time.time()) + 3600}
    return {"Authorization": "Bearer " + jwt.encode(claims, "test-secret-for-pytest-only-0123456789", algorithm="HS256")}


class FakeProvider:
    def __init__(self, name, currency):
        self.name, self.currency = name, currency
        self.result = PaymentStatus(False, 0, currency)
        self.configured = True

    def start(self, order, email, success_url, cancel_url):
        if not self.configured:
            raise NotConfigured("no key")
        assert f"order={order['id']}" in success_url
        return Checkout(url=f"https://pay.example/{order['id']}", provider_ref=f"ref_{order['id']}")

    def status(self, order):
        return self.result


@pytest.fixture
def billing():
    fakes = {"stripe": FakeProvider("stripe", "GBP"), "paystack": FakeProvider("paystack", "NGN")}
    app.dependency_overrides[get_providers] = lambda: fakes
    yield fakes
    app.dependency_overrides.pop(get_providers, None)


def test_packs_are_listed_publicly():
    body = TestClient(app).get("/billing/packs").json()
    assert body["packs"] == PACKS
    assert {p["currency"] for p in body["providers"]} == {"GBP", "NGN"}


def test_checkout_uses_server_prices_and_confirm_adds_credits_once(billing):
    c = TestClient(app, headers=auth("buyer-1", "buyer1@example.com"))
    start = c.get("/me").json()["credits"]
    pack = PACKS[0]

    r = c.post("/billing/checkout", json={"pack": pack["key"], "provider": "stripe", "amount": 1})
    assert r.status_code == 200, r.text
    order_id = r.json()["order_id"]
    assert r.json()["url"].endswith(order_id)
    order = accounts.get_order(order_id)
    assert order["amount_minor"] == round(pack["prices"]["GBP"] * 100)  # the "amount": 1 was ignored
    assert order["provider_ref"] == f"ref_{order_id}"

    # not paid yet
    assert c.post(f"/billing/orders/{order_id}/confirm").json()["status"] == "pending"
    billing["stripe"].result = PaymentStatus(True, order["amount_minor"], "GBP")
    first = c.post(f"/billing/orders/{order_id}/confirm").json()
    second = c.post(f"/billing/orders/{order_id}/confirm").json()
    assert first["status"] == second["status"] == "paid"
    assert second["credits"] == start + pack["credits"]


def test_underpayment_adds_nothing(billing):
    c = TestClient(app, headers=auth("buyer-2", "buyer2@example.com"))
    start = c.get("/me").json()["credits"]
    order_id = c.post("/billing/checkout", json={"pack": PACKS[1]["key"], "provider": "paystack"}).json()["order_id"]
    billing["paystack"].result = PaymentStatus(True, 100, "NGN")
    body = c.post(f"/billing/orders/{order_id}/confirm").json()
    assert body["status"] == "mismatch" and body["credits"] == start


def test_orders_are_private_and_inputs_checked(billing):
    c = TestClient(app, headers=auth("buyer-3", "buyer3@example.com"))
    order_id = c.post("/billing/checkout", json={"pack": PACKS[0]["key"], "provider": "stripe"}).json()["order_id"]
    other = TestClient(app, headers=auth("buyer-4", "buyer4@example.com"))
    assert other.post(f"/billing/orders/{order_id}/confirm").status_code == 404
    assert order_id not in [o["id"] for o in other.get("/billing/orders").json()["orders"]]
    assert order_id in [o["id"] for o in c.get("/billing/orders").json()["orders"]]
    assert c.post("/billing/checkout", json={"pack": "free-money", "provider": "stripe"}).status_code == 422
    assert c.post("/billing/checkout", json={"pack": PACKS[0]["key"], "provider": "bitcoin"}).status_code == 422
    assert TestClient(app).post("/billing/checkout", json={"pack": PACKS[0]["key"], "provider": "stripe"}).status_code == 401


def test_missing_keys_give_a_clear_message(billing):
    billing["stripe"].configured = False
    c = TestClient(app, headers=auth("buyer-5", "buyer5@example.com"))
    r = c.post("/billing/checkout", json={"pack": PACKS[0]["key"], "provider": "stripe"})
    assert r.status_code == 503 and "set up" in r.json()["detail"]


def _stripe_event(order, paid=True):
    return json.dumps({"type": "checkout.session.completed", "data": {"object": {
        "client_reference_id": order["id"], "payment_status": "paid" if paid else "unpaid",
        "amount_total": order["amount_minor"], "currency": order["currency"].lower()}}}).encode()


def test_stripe_webhook_adds_credits_and_rejects_forgeries(billing, monkeypatch):
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    c = TestClient(app, headers=auth("buyer-6", "buyer6@example.com"))
    start = c.get("/me").json()["credits"]
    order = accounts.get_order(c.post("/billing/checkout", json={"pack": PACKS[0]["key"], "provider": "stripe"}).json()["order_id"])
    body = _stripe_event(order)

    forged = TestClient(app).post("/billing/webhooks/stripe", content=body, headers={"stripe-signature": "t=1,v1=bad"})
    assert forged.status_code == 400
    assert c.get("/me").json()["credits"] == start

    t = str(int(time.time()))
    sig = hmac.new(b"whsec_test", f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    for _ in range(2):  # providers retry webhooks; credits must still be added once
        ok = TestClient(app).post("/billing/webhooks/stripe", content=body, headers={"stripe-signature": f"t={t},v1={sig}"})
        assert ok.status_code == 200
    assert c.get("/me").json()["credits"] == start + PACKS[0]["credits"]


def test_paystack_webhook_adds_credits_and_rejects_forgeries(billing, monkeypatch):
    monkeypatch.setenv("PAYSTACK_SECRET_KEY", "sk_test_paystack")
    c = TestClient(app, headers=auth("buyer-7", "buyer7@example.com"))
    start = c.get("/me").json()["credits"]
    order = accounts.get_order(c.post("/billing/checkout", json={"pack": PACKS[2]["key"], "provider": "paystack"}).json()["order_id"])
    body = json.dumps({"event": "charge.success", "data": {
        "reference": order["id"], "status": "success", "amount": order["amount_minor"], "currency": "NGN"}}).encode()

    assert TestClient(app).post("/billing/webhooks/paystack", content=body,
                                headers={"x-paystack-signature": "nope"}).status_code == 400
    sig = hmac.new(b"sk_test_paystack", body, hashlib.sha512).hexdigest()
    assert TestClient(app).post("/billing/webhooks/paystack", content=body,
                                headers={"x-paystack-signature": sig}).status_code == 200
    assert c.get("/me").json()["credits"] == start + PACKS[2]["credits"]
