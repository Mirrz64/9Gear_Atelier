"""Floor plan endpoints, tested on a small app so they don't depend on the rest of main.py."""

import json
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app import accounts
from app.floorplans import COST_KEY, build_router

PLAN = {
    "floors": ["Ground floor"],
    "rooms": [
        {"id": "hall", "name": "Hall", "floor": 0, "kind": "circulation", "x": 0, "z": 0, "w": 2, "d": 4},
        {"id": "lounge", "name": "Lounge", "floor": 0, "kind": "living", "x": 2, "z": 0, "w": 4, "d": 4,
         "dims_label": "4.00m x 4.00m"},
    ],
    "doors": [{"a": "hall", "b": "lounge"}, {"a": "hall", "b": "outside"}],
}


class FakeAnalyst:
    name = "fake"

    def __init__(self, reply=json.dumps(PLAN), fail=False):
        self.reply, self.fail, self.calls = reply, fail, 0

    def describe(self, image, prompt):
        self.calls += 1
        if self.fail:
            from atelier_engine import ProviderError

            raise ProviderError("down")
        return self.reply


def png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (900, 700), "white").save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def make_client(tmp_path):
    previous = accounts._db_path
    accounts.init(tmp_path / "test.db")

    def signed_in(x_user: str = Header("u1")):
        accounts.ensure_user(x_user, f"{x_user}@example.com")
        return SimpleNamespace(id=x_user, email=f"{x_user}@example.com")

    def charge(user, amount, reason, ref=None):
        try:
            accounts.charge(user.id, amount, reason, ref)
        except accounts.InsufficientCredits as exc:
            raise HTTPException(402, str(exc)) from exc

    def build(analyst):
        app = FastAPI()
        app.include_router(
            build_router(signed_in=signed_in, charge=charge, storage_dir=tmp_path, analyst_dependency=lambda: analyst)
        )
        return TestClient(app)

    yield build
    if previous is not None:
        accounts.init(previous)  # hand the main test database back to any tests that run after these


def upload(client, user="u1"):
    return client.post(
        "/floorplans",
        files={"image": ("plan.png", png(), "image/png")},
        data={"name": "  12 Oak   Road "},
        headers={"x-user": user},
    )


def test_plan_keeps_detail_for_small_print(make_client, monkeypatch):
    import app.floorplans as fp

    seen = {}
    real = fp.read_floorplan

    def spy(image, analyst):
        seen["size"] = image.size
        return real(image, analyst)

    monkeypatch.setattr(fp, "read_floorplan", spy)
    client = make_client(FakeAnalyst())
    buf = BytesIO()
    Image.new("RGB", (3000, 2000), "white").save(buf, format="PNG")
    res = client.post("/floorplans", files={"image": ("plan.png", buf.getvalue(), "image/png")}, headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    assert max(seen["size"]) == 2000


def test_upload_reads_plan_and_charges(make_client):
    client = make_client(FakeAnalyst())
    res = upload(client)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["name"] == "12 Oak Road"
    assert body["confirmed"] is False
    assert [r["id"] for r in body["layout"]["rooms"]] == ["hall", "lounge"]
    assert body["image_url"].endswith("/plan.png")
    assert "owner_id" not in body
    assert accounts.balance("u1") == accounts.STARTER_CREDITS - accounts.COSTS[COST_KEY]


def test_failed_read_is_refunded(make_client):
    client = make_client(FakeAnalyst(fail=True))
    res = upload(client)
    assert res.status_code == 502
    assert "refunded" in res.json()["detail"]
    assert accounts.balance("u1") == accounts.STARTER_CREDITS


def test_unreadable_reply_is_refunded(make_client):
    client = make_client(FakeAnalyst(reply='{"rooms": []}'))
    assert upload(client).status_code == 502
    assert accounts.balance("u1") == accounts.STARTER_CREDITS


def test_bad_image_is_rejected_without_charge(make_client):
    client = make_client(FakeAnalyst())
    res = client.post("/floorplans", files={"image": ("x.png", b"nope", "image/png")}, headers={"x-user": "u1"})
    assert res.status_code == 422
    assert accounts.balance("u1") == accounts.STARTER_CREDITS


def test_save_confirms_and_cleans_layout(make_client):
    client = make_client(FakeAnalyst())
    plan = upload(client).json()
    layout = plan["layout"]
    layout["rooms"][1]["w"] = 4.5
    layout["rooms"].append({"name": "Bad", "x": 0, "z": 0, "w": 0, "d": 0})
    res = client.put(f"/floorplans/{plan['id']}", json={"layout": layout, "name": "Oak Road"}, headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["confirmed"] is True and body["name"] == "Oak Road"
    assert [r["w"] for r in body["layout"]["rooms"]] == [2, 4.5]

    empty = dict(layout, rooms=[])
    assert client.put(f"/floorplans/{plan['id']}", json={"layout": empty}, headers={"x-user": "u1"}).status_code == 422


def test_plans_are_private(make_client):
    client = make_client(FakeAnalyst())
    plan = upload(client).json()
    assert client.get(f"/floorplans/{plan['id']}", headers={"x-user": "u2"}).status_code == 404
    assert client.get("/floorplans", headers={"x-user": "u2"}).json() == {"floorplans": []}
    mine = client.get("/floorplans", headers={"x-user": "u1"}).json()["floorplans"]
    assert [p["id"] for p in mine] == [plan["id"]] and mine[0]["room_count"] == 2
    assert client.get("/floorplans/../../etc", headers={"x-user": "u1"}).status_code == 404


def test_delete(make_client):
    client = make_client(FakeAnalyst())
    plan = upload(client).json()
    assert client.delete(f"/floorplans/{plan['id']}", headers={"x-user": "u2"}).status_code == 404
    assert client.delete(f"/floorplans/{plan['id']}", headers={"x-user": "u1"}).status_code == 204
    assert client.get(f"/floorplans/{plan['id']}", headers={"x-user": "u1"}).status_code == 404
