"""Floor plan endpoints, tested on a small app so they don't depend on the rest of main.py."""

import json
import uuid
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app import accounts
from app.floorplans import COST_KEY, build_router
from atelier_engine import clean_studio

STUDIO = {"currency": "GBP", "markup_percent": 10, "price_list": [{"name": "Sofa", "price": 400, "unit": "each"}]}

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

    def build(analyst, image_router=None, save_design=None):
        app = FastAPI()
        app.include_router(
            build_router(
                signed_in=signed_in, charge=charge, storage_dir=tmp_path, analyst_dependency=lambda: analyst,
                router_dependency=lambda: image_router, save_design=save_design,
                studio_for=lambda user_id, plan_id=None: clean_studio(STUDIO, has_logo=False),
            )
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

    def spy(image, analyst, hint=""):
        seen["size"] = image.size
        return real(image, analyst, hint)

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


# ---------- furnishing one room ----------

FURNITURE = {"furniture": [
    {"type": "sofa", "x": 0.3, "z": 2.8, "w": 2.1, "d": 0.9, "rotation": 180},
    {"type": "tv_unit", "x": 1.0, "z": 0.1, "w": 1.6, "d": 0.4, "rotation": 0},
]}


def test_furnishing_a_room_charges_once_saves_a_draft_and_reports_issues(make_client):
    analyst = FakeAnalyst(json.dumps(PLAN))
    client = make_client(analyst)
    plan_id = upload(client).json()["id"]
    before = accounts.balance("u1")

    analyst.reply = json.dumps(FURNITURE)
    res = client.post(f"/floorplans/{plan_id}/rooms/lounge/furnish", json={"style": "Scandinavian"},
                      headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert [f["type"] for f in body["layout"]["furniture"]] == ["sofa", "tv_unit"]
    assert all(f["room"] == "lounge" for f in body["layout"]["furniture"])
    assert isinstance(body["issues"], list) and body["attempts"] >= 1
    assert accounts.balance("u1") == before - accounts.COSTS["furnish_room"]
    saved = client.get(f"/floorplans/{plan_id}", headers={"x-user": "u1"}).json()
    assert len(saved["layout"]["furniture"]) == 2
    assert saved["confirmed"] is False


def test_furnishing_an_unknown_room_is_a_404_and_costs_nothing(make_client):
    client = make_client(FakeAnalyst())
    plan_id = upload(client).json()["id"]
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/rooms/ghost/furnish", json={}, headers={"x-user": "u1"})
    assert res.status_code == 404
    assert accounts.balance("u1") == before


def test_failed_furnishing_is_refunded(make_client):
    analyst = FakeAnalyst()
    client = make_client(analyst)
    plan_id = upload(client).json()["id"]
    before = accounts.balance("u1")
    analyst.fail = True
    res = client.post(f"/floorplans/{plan_id}/rooms/lounge/furnish", json={}, headers={"x-user": "u1"})
    assert res.status_code == 502
    assert "refunded" in res.json()["detail"]
    assert accounts.balance("u1") == before


def test_other_peoples_plans_cannot_be_furnished(make_client):
    client = make_client(FakeAnalyst())
    plan_id = upload(client).json()["id"]
    res = client.post(f"/floorplans/{plan_id}/rooms/lounge/furnish", json={}, headers={"x-user": "u2"})
    assert res.status_code == 404


# ---------- top-down drawing and styled render ----------

class FakeImageRouter:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def edit(self, image, prompt):
        self.calls.append(prompt)
        if self.fail:
            from atelier_engine import AllProvidersFailed

            raise AllProvidersFailed([])
        return SimpleNamespace(image=Image.new("RGB", (64, 64), "white"), provider="fake", seconds=1.26, attempts=[])


def test_sketch_is_free_and_saved(make_client, tmp_path):
    client = make_client(FakeAnalyst())
    plan_id = upload(client).json()["id"]
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/rooms/lounge/sketch", headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    url = res.json()["sketch_url"]
    assert url.startswith(f"/files/floorplans/{plan_id}/sketch-lounge.png")
    assert (tmp_path / "floorplans" / plan_id / "sketch-lounge.png").exists()
    assert accounts.balance("u1") == before


def test_sketch_of_an_unknown_room_or_someone_elses_plan_is_a_404(make_client):
    client = make_client(FakeAnalyst())
    plan_id = upload(client).json()["id"]
    assert client.post(f"/floorplans/{plan_id}/rooms/ghost/sketch", headers={"x-user": "u1"}).status_code == 404
    assert client.post(f"/floorplans/{plan_id}/rooms/lounge/sketch", headers={"x-user": "u2"}).status_code == 404


def test_styled_render_charges_and_returns_both_pictures(make_client, tmp_path):
    fake = FakeImageRouter()
    client = make_client(FakeAnalyst(), fake)
    plan_id = upload(client).json()["id"]
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/rooms/lounge/render",
                      json={"mode": "interior", "style": "scandinavian"}, headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["provider"] == "fake" and body["seconds"] == 1.3
    assert "render-lounge.png" in body["image_url"] and "sketch-lounge.png" in body["sketch_url"]
    assert (tmp_path / "floorplans" / plan_id / "render-lounge.png").exists()
    assert "Scandinavian" in fake.calls[0]
    assert accounts.balance("u1") == before - accounts.COSTS["topdown_render"]


def test_bad_style_is_rejected_before_charging(make_client):
    fake = FakeImageRouter()
    client = make_client(FakeAnalyst(), fake)
    plan_id = upload(client).json()["id"]
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/rooms/lounge/render",
                      json={"mode": "interior", "style": "nonsense"}, headers={"x-user": "u1"})
    assert res.status_code == 422
    assert fake.calls == [] and accounts.balance("u1") == before


def test_failed_render_is_refunded(make_client):
    client = make_client(FakeAnalyst(), FakeImageRouter(fail=True))
    plan_id = upload(client).json()["id"]
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/rooms/lounge/render",
                      json={"mode": "interior", "style": "scandinavian"}, headers={"x-user": "u1"})
    assert res.status_code == 502 and "refunded" in res.json()["detail"]
    assert accounts.balance("u1") == before


def test_deleting_a_plan_removes_its_pictures(make_client, tmp_path):
    client = make_client(FakeAnalyst(), FakeImageRouter())
    plan_id = upload(client).json()["id"]
    client.post(f"/floorplans/{plan_id}/rooms/lounge/render", json={"mode": "interior", "style": "scandinavian"},
                headers={"x-user": "u1"})
    assert client.delete(f"/floorplans/{plan_id}", headers={"x-user": "u1"}).status_code == 204
    assert not (tmp_path / "floorplans" / plan_id).exists()


def test_checking_a_room_is_free_reports_issues_and_door_positions(make_client):
    analyst = FakeAnalyst(json.dumps(PLAN))
    client = make_client(analyst)
    plan = upload(client).json()
    before = accounts.balance("u1")
    layout = plan["layout"]
    layout["furniture"] = [
        {"id": "a", "room": "lounge", "type": "sofa", "x": 0.0, "z": 0.0, "w": 2.1, "d": 0.9, "rotation": 0, "name": ""},
        {"id": "b", "room": "lounge", "type": "tv_unit", "x": 1.0, "z": 0.3, "w": 1.4, "d": 0.4, "rotation": 0, "name": ""},
    ]
    res = client.post(f"/floorplans/{plan['id']}/rooms/lounge/check", json={"layout": layout}, headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert any(i["kind"] == "overlap" for i in body["issues"])
    assert isinstance(body["doors"], list) and isinstance(body["windows"], list)
    assert all("index" in d for d in body["doors"]) and body["doors"], "doors carry their index so they can be edited"
    assert accounts.balance("u1") == before  # free
    saved = client.get(f"/floorplans/{plan['id']}", headers={"x-user": "u1"}).json()
    assert saved["layout"]["furniture"] == []  # nothing was saved


def test_checking_an_unknown_room_is_a_404(make_client):
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan = upload(client).json()
    res = client.post(f"/floorplans/{plan['id']}/rooms/ghost/check", json={"layout": plan["layout"]},
                      headers={"x-user": "u1"})
    assert res.status_code == 404


# ---------- room photos and designing from them ----------

def saved_design(result, user, batch_id):
    return {"id": uuid.uuid4().hex, "image_url": "/files/x/design.png", "original_url": "/files/x/original.png",
            "mode": result.mode, "style": result.style, "variant": result.variant, "palette": result.palette,
            "created_at": 1.0}


def add_photo(client, plan_id, room="lounge"):
    return client.post(f"/floorplans/{plan_id}/rooms/{room}/photos",
                       files={"image": ("room.png", png(), "image/png")}, headers={"x-user": "u1"})


def test_a_photo_is_attached_to_a_room_for_free_and_served_back(make_client, tmp_path):
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan_id = upload(client).json()["id"]
    before = accounts.balance("u1")
    res = add_photo(client, plan_id)
    assert res.status_code == 201, res.text
    photos = res.json()["photos"]
    assert len(photos) == 1 and photos[0]["room"] == "lounge" and photos[0]["designs"] == []
    assert (tmp_path / "floorplans" / plan_id / f"photo-{photos[0]['id']}.png").exists()
    assert accounts.balance("u1") == before
    assert client.get(f"/floorplans/{plan_id}", headers={"x-user": "u1"}).json()["photos"][0]["id"] == photos[0]["id"]


def test_a_photo_needs_a_real_room_and_a_real_image(make_client):
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan_id = upload(client).json()["id"]
    assert add_photo(client, plan_id, room="ghost").status_code == 404
    bad = client.post(f"/floorplans/{plan_id}/rooms/lounge/photos",
                      files={"image": ("x.png", b"not an image", "image/png")}, headers={"x-user": "u1"})
    assert bad.status_code == 422


def test_removing_a_photo_deletes_its_file(make_client, tmp_path):
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan_id = upload(client).json()["id"]
    photo_id = add_photo(client, plan_id).json()["photos"][0]["id"]
    res = client.delete(f"/floorplans/{plan_id}/photos/{photo_id}", headers={"x-user": "u1"})
    assert res.status_code == 200 and res.json()["photos"] == []
    assert not (tmp_path / "floorplans" / plan_id / f"photo-{photo_id}.png").exists()


def test_designing_a_photo_charges_per_option_uses_room_context_and_links_the_designs(make_client):
    image_router = FakeImageRouter()
    client = make_client(FakeAnalyst(json.dumps(PLAN)), image_router, save_design=saved_design)
    plan_id = upload(client).json()["id"]
    photo_id = add_photo(client, plan_id).json()["photos"][0]["id"]
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/photos/{photo_id}/design",
                      json={"mode": "interior", "style": "modern", "variations": 2}, headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body["photos"][0]["designs"]) == 2 and body["failed"] == 0
    assert accounts.balance("u1") == before - 2 * accounts.COSTS["design_option"]
    assert all(" m by " in c for c in image_router.calls)  # the room's size is in the prompt
    assert all("Keep the room's walls" in c for c in image_router.calls)


def test_a_failed_design_is_refunded_and_a_bad_style_costs_nothing(make_client):
    client = make_client(FakeAnalyst(json.dumps(PLAN)), FakeImageRouter(fail=True), save_design=saved_design)
    plan_id = upload(client).json()["id"]
    photo_id = add_photo(client, plan_id).json()["photos"][0]["id"]
    before = accounts.balance("u1")
    bad = client.post(f"/floorplans/{plan_id}/photos/{photo_id}/design",
                      json={"mode": "interior", "style": "no-such-style"}, headers={"x-user": "u1"})
    assert bad.status_code == 422 and accounts.balance("u1") == before
    res = client.post(f"/floorplans/{plan_id}/photos/{photo_id}/design",
                      json={"mode": "interior", "style": "modern", "variations": 1}, headers={"x-user": "u1"})
    assert res.status_code == 502
    assert accounts.balance("u1") == before


# ---------- placing a finished design's furniture on the plan ----------

def design_on_disk(tmp_path):
    """A saved_design that also writes a real picture, so the plan can read it back."""
    def save(result, user, batch_id):
        design_id = uuid.uuid4().hex
        folder = tmp_path / design_id
        folder.mkdir()
        (folder / "design.png").write_bytes(png())
        return {"id": design_id, "image_url": f"/files/{design_id}/design.png", "original_url": "",
                "mode": result.mode, "style": result.style, "variant": result.variant,
                "palette": result.palette, "created_at": 1.0}
    return save


def designed_photo(client, tmp_path_unused=None):
    plan_id = upload(client).json()["id"]
    photo_id = add_photo(client, plan_id).json()["photos"][0]["id"]
    body = client.post(f"/floorplans/{plan_id}/photos/{photo_id}/design",
                       json={"mode": "interior", "style": "modern", "variations": 1}, headers={"x-user": "u1"}).json()
    return plan_id, photo_id, body["photos"][0]["designs"][0]["id"]


def test_placing_a_designs_furniture_charges_once_and_updates_the_plan(make_client, tmp_path):
    analyst = FakeAnalyst(json.dumps(PLAN))
    client = make_client(analyst, FakeImageRouter(), save_design=design_on_disk(tmp_path))
    plan_id, photo_id, design_id = designed_photo(client)
    analyst.reply = json.dumps(FURNITURE)
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/photos/{photo_id}/designs/{design_id}/place", headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert {f["type"] for f in body["layout"]["furniture"]} == {"sofa", "tv_unit"}
    assert body["room"] == "lounge" and "issues" in body
    assert accounts.balance("u1") == before - accounts.COSTS["place_from_design"]


def test_a_failed_read_of_a_design_is_refunded_and_strangers_get_nothing(make_client, tmp_path):
    analyst = FakeAnalyst(json.dumps(PLAN))
    client = make_client(analyst, FakeImageRouter(), save_design=design_on_disk(tmp_path))
    plan_id, photo_id, design_id = designed_photo(client)
    url = f"/floorplans/{plan_id}/photos/{photo_id}/designs/{design_id}/place"
    before = accounts.balance("u1")
    analyst.fail = True
    assert client.post(url, headers={"x-user": "u1"}).status_code == 502
    assert accounts.balance("u1") == before
    assert client.post(url.replace(design_id, "nope"), headers={"x-user": "u1"}).status_code == 404
    assert client.post(url, headers={"x-user": "u2"}).status_code == 404


# ---------- a quote for the furniture on the plan ----------

def plan_with_furniture(client, analyst):
    plan_id = upload(client).json()["id"]
    analyst.reply = json.dumps({"furniture": FURNITURE["furniture"] + [
        {"type": "sofa", "x": 0.3, "z": 1.6, "w": 2.1, "d": 0.9, "rotation": 180}]})
    client.post(f"/floorplans/{plan_id}/rooms/lounge/furnish", json={}, headers={"x-user": "u1"})
    return plan_id


def test_a_quote_is_priced_from_the_studio_price_list_and_is_free(make_client):
    analyst = FakeAnalyst(json.dumps(PLAN))
    client = make_client(analyst)
    plan_id = plan_with_furniture(client, analyst)
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/quote", headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    quote = res.json()
    sofas = [line for line in quote["lines"] if line["name"].lower() == "sofa"]
    assert sofas and sofas[0]["category"] == "Lounge" and sofas[0]["unit_price"] == 400
    assert quote["totals"]["total"] > 0 and accounts.balance("u1") == before
    assert client.get(f"/floorplans/{plan_id}/quote", headers={"x-user": "u1"}).json()["lines"] == quote["lines"]
    quote["lines"][0]["unit_price"] = 10
    saved = client.put(f"/floorplans/{plan_id}/quote", json=quote, headers={"x-user": "u1"})
    assert saved.status_code == 200 and saved.json()["lines"][0]["unit_price"] == 10
    assert client.get(f"/floorplans/{plan_id}/quote", headers={"x-user": "u2"}).status_code == 404


def test_a_quote_needs_furniture_first(make_client):
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan_id = upload(client).json()["id"]
    assert client.post(f"/floorplans/{plan_id}/quote", headers={"x-user": "u1"}).status_code == 409


# ---------- event hall layouts ----------

HALL_PLAN = {
    "floors": ["Ground floor"],
    "rooms": [{"id": "hall", "name": "Main hall", "floor": 0, "kind": "other", "x": 0, "z": 0, "w": 16, "d": 12}],
    "doors": [{"a": "hall", "b": "outside"}],
}


def test_an_event_layout_is_free_and_reports_who_is_seated(make_client):
    client = make_client(FakeAnalyst(json.dumps(HALL_PLAN)))
    plan_id = upload(client).json()["id"]
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/rooms/hall/event-layout",
                      json={"guests": 60, "arrangement": "rounds", "seats": 10, "stage": True}, headers={"x-user": "u1"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["seated"] == 60 and body["guests"] == 60
    assert {f["type"] for f in body["layout"]["furniture"]} == {"round_table", "stage"}
    assert accounts.balance("u1") == before


def test_event_layout_rejects_bad_input(make_client):
    client = make_client(FakeAnalyst(json.dumps(HALL_PLAN)))
    plan_id = upload(client).json()["id"]
    url = f"/floorplans/{plan_id}/rooms/hall/event-layout"
    h = {"x-user": "u1"}
    assert client.post(url, json={"guests": 0}, headers=h).status_code == 422
    assert client.post(url, json={"guests": 10, "arrangement": "disco"}, headers=h).status_code == 422
    assert client.post(url, json={"guests": "many"}, headers=h).status_code == 422
    assert client.post(f"/floorplans/{plan_id}/rooms/ghost/event-layout", json={"guests": 10}, headers=h).status_code == 404
    assert client.post(url, json={"guests": 10}, headers={"x-user": "u2"}).status_code == 404


# ---------- the tour video ----------


def tour_plan(client, tmp_path, rooms=("hall", "lounge"), walkthrough_in=()):
    """A plan with one finished design in each of `rooms`; `walkthrough_in` rooms also have a walkthrough clip."""
    plan_id = upload(client).json()["id"]
    path = tmp_path / "floorplans" / plan_id / "plan.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["photos"] = []
    for n, room in enumerate(rooms):
        design_id = uuid.uuid4().hex
        folder = tmp_path / design_id
        folder.mkdir()
        (folder / "design.png").write_bytes(png())
        (folder / "original.png").write_bytes(png())
        if room in walkthrough_in:
            (folder / "walkthrough.mp4").write_bytes(b"clip")
        record["photos"].append({"id": f"p{n}", "room": room, "created_at": 1.0, "designs": [{"id": design_id, "created_at": 1.0}]})
    path.write_text(json.dumps(record), encoding="utf-8")
    return plan_id


def test_a_tour_lists_walkthroughs_first_and_falls_back_to_reveals(make_client, tmp_path):
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan_id = tour_plan(client, tmp_path, walkthrough_in=("lounge",))
    body = client.get(f"/floorplans/{plan_id}/tour", headers={"x-user": "u1"}).json()
    assert body["status"] == "none"
    assert [(s["room"], s["kind"]) for s in body["sources"]] == [("hall", "reveal"), ("lounge", "walkthrough")]


def test_a_tour_needs_designs_in_two_rooms(make_client, tmp_path):
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan_id = tour_plan(client, tmp_path, rooms=("lounge",))
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/tour", headers={"x-user": "u1"})
    assert res.status_code == 409 and accounts.balance("u1") == before


def test_making_a_tour_is_free_is_reused_and_is_private(make_client, tmp_path, monkeypatch):
    import app.floorplans as fp

    calls = []

    def fake_render(layout, stops, title, subtitle, footer):
        calls.append([(s.room_id, s.kind) for s in stops])
        return b"\x00\x00\x00\x18ftypmp42tour"

    monkeypatch.setattr(fp, "render_tour", fake_render)
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan_id = tour_plan(client, tmp_path, walkthrough_in=("hall",))
    before = accounts.balance("u1")
    res = client.post(f"/floorplans/{plan_id}/tour", headers={"x-user": "u1"})
    assert res.status_code == 202
    assert [s["room"] for s in res.json()["sources"]] == ["hall", "lounge"]   # the page relies on this
    status = client.get(f"/floorplans/{plan_id}/tour", headers={"x-user": "u1"}).json()
    assert status["status"] == "done" and status["video_url"].endswith("/tour.mp4")
    assert calls == [[("hall", "walkthrough"), ("lounge", "reveal")]]
    assert (tmp_path / "floorplans" / plan_id / "tour.mp4").read_bytes().endswith(b"tour")
    assert accounts.balance("u1") == before

    client.post(f"/floorplans/{plan_id}/tour", headers={"x-user": "u1"})
    assert len(calls) == 1                                          # reused
    client.post(f"/floorplans/{plan_id}/tour?refresh=true", headers={"x-user": "u1"})
    assert len(calls) == 2

    assert client.get(f"/floorplans/{plan_id}/tour", headers={"x-user": "someone-else"}).status_code == 404
    assert client.post(f"/floorplans/{plan_id}/tour", headers={"x-user": "someone-else"}).status_code == 404


def test_a_tour_that_fails_to_render_says_so(make_client, tmp_path, monkeypatch):
    import app.floorplans as fp

    def broken(*args, **kwargs):
        raise RuntimeError("ffmpeg exploded")

    monkeypatch.setattr(fp, "render_tour", broken)
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan_id = tour_plan(client, tmp_path)
    client.post(f"/floorplans/{plan_id}/tour", headers={"x-user": "u1"})
    status = client.get(f"/floorplans/{plan_id}/tour", headers={"x-user": "u1"}).json()
    assert status["status"] == "failed" and "ffmpeg exploded" not in status["error"]


def test_a_real_tour_renders_from_the_plan(make_client, tmp_path):
    import shutil

    try:
        import imageio_ffmpeg  # noqa: F401
    except ImportError:
        if not shutil.which("ffmpeg"):
            pytest.skip("ffmpeg is not installed")
    client = make_client(FakeAnalyst(json.dumps(PLAN)))
    plan_id = tour_plan(client, tmp_path)
    client.post(f"/floorplans/{plan_id}/tour", headers={"x-user": "u1"})
    status = client.get(f"/floorplans/{plan_id}/tour", headers={"x-user": "u1"}).json()
    assert status["status"] == "done", status
    assert (tmp_path / "floorplans" / plan_id / "tour.mp4").read_bytes()[4:8] == b"ftyp"


class RecordingRouter(FakeImageRouter):
    references: list = []

    def edit(self, image, prompt, reference=None):
        self.references.append(reference)
        return super().edit(image, prompt)


def test_the_top_down_picture_follows_the_design_in_use(make_client, tmp_path):
    analyst = FakeAnalyst(json.dumps(PLAN))
    images = RecordingRouter()
    images.references = []
    client = make_client(analyst, images, save_design=design_on_disk(tmp_path))
    plan_id, photo_id, design_id = designed_photo(client)
    body = {"mode": "interior", "style": "modern"}
    url = f"/floorplans/{plan_id}/rooms/lounge/render"
    images.references.clear()  # designing the photo used the router too

    first = client.post(url, json=body, headers={"x-user": "u1"}).json()
    assert first["from_design"] is False and images.references == [None]

    analyst.reply = json.dumps(FURNITURE)
    client.post(f"/floorplans/{plan_id}/photos/{photo_id}/designs/{design_id}/place", headers={"x-user": "u1"})
    second = client.post(url, json=body, headers={"x-user": "u1"}).json()
    assert second["from_design"] is True and images.references[-1] is not None
