"""Style me: brief, suggestion, pictures, 360 view, credits and privacy. No real AI calls."""

import io
import json
import time

import jwt
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import accounts
from app.fashion import routes, stylist
from app.main import app, get_router, get_video_provider

client = TestClient(app)


class FakeStylist:
    pieces = [
        {"category": "outerwear", "name": "Beige blazer", "colour": "beige", "brand": "Marks & Spencer"},
        {"category": "shoes", "name": "Oxford shoes", "colour": "black", "brand": "Clarks"},
        {"category": "spaceship", "name": "Rocket", "colour": "", "brand": ""},
    ]

    def reply(self, system, prompt):
        return json.dumps({"title": "Smart", "why": "It suits.", "pieces": self.pieces})


class FakeRouter:
    fail = False

    def __init__(self):
        self.prompts = []

    def edit(self, image, prompt, reference=None):
        if self.fail:
            raise RuntimeError("provider down")
        self.prompts.append(prompt)

        class Result:
            pass

        result = Result()
        result.image = Image.new("RGB", (64, 64), "tan")
        return result


class FakeVideo:
    fail = False

    def animate(self, image, prompt, seconds=None):
        return b"" if self.fail else b"mp4-bytes"


@pytest.fixture
def fakes():
    who, drawer, video = FakeStylist(), FakeRouter(), FakeVideo()
    app.dependency_overrides.update({
        routes.get_stylist: lambda: who, get_router: lambda: drawer, get_video_provider: lambda: video,
    })
    yield who, drawer, video
    app.dependency_overrides.clear()


def _headers(who):
    token = jwt.encode(
        {"sub": who, "email": f"{who}@example.com", "aud": "authenticated", "exp": time.time() + 600},
        "test-secret-for-pytest-only-0123456789", algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def _profile(who, photo=True):
    made = client.post("/fashion/profiles", headers=_headers(who), json={
        "kind": "self", "name": "Ada", "adult": True, "consent": True,
        "sizes": {"top": "M", "shoe": "7"},
    }).json()
    if photo:
        out = io.BytesIO()
        Image.new("RGB", (40, 80), "navy").save(out, format="JPEG")
        client.post(f"/fashion/profiles/{made['id']}/photo", headers=_headers(who),
                    files={"image": ("a.jpg", out.getvalue(), "image/jpeg")})
    return made["id"]


def _style(who, pid, **extra):
    body = {"occasion": "wedding", "colours": ["beige"], "share_photo": True, **extra}
    return client.post(f"/fashion/profiles/{pid}/looks", headers=_headers(who), json=body)


def test_a_look_has_pictures_brands_and_sizes_from_the_profile(fakes):
    pid = _profile("s1")
    before = accounts.balance("s1") if accounts.user_exists("s1") else None
    made = _style("s1", pid)
    assert made.status_code == 201, made.text
    look = client.get(f"/fashion/looks/{made.json()['looks'][0]['id']}", headers=_headers("s1")).json()
    assert look["pictures"]["status"] == "done"
    assert [(p["name"], p["size"]) for p in look["pieces"]] == [("Beige blazer", "M"), ("Oxford shoes", "UK 7")]
    assert accounts.balance("s1") == before - routes.LOOK_COST
    for name in ("worn.jpg", "0.jpg", "1.jpg"):
        assert client.get(f"/fashion/looks/{look['id']}/media/{name}", headers=_headers("s1")).status_code == 200
        assert client.get(f"/fashion/looks/{look['id']}/media/{name}").status_code == 401
        assert client.get(f"/fashion/looks/{look['id']}/media/{name}", headers=_headers("spy")).status_code == 404
    assert client.get(f"/fashion/looks/{look['id']}/media/fashion.db", headers=_headers("s1")).status_code == 404


@pytest.mark.parametrize("change", [
    {"occasion": " "}, {"share_photo": False}, {"options": 9}, {"options": "2"}, {"colours": ["plaid"]},
    {"source": "wardrobe"},
])
def test_bad_briefs_cost_nothing(fakes, change):
    who = f"b-{json.dumps(change)}"
    pid = _profile(who)
    before = accounts.balance(who)
    assert _style(who, pid, **change).status_code == 422
    assert accounts.balance(who) == before


def test_a_photo_is_needed(fakes):
    assert _style("s2", _profile("s2", photo=False)).status_code == 422


def test_failures_are_refunded(fakes):
    stylist_, drawer, _ = fakes
    pid = _profile("s3")
    before = accounts.balance("s3")
    stylist_.pieces = [{"category": "top", "name": "Lace lingerie"}, {"category": "shoes", "name": "Heels"}]
    assert _style("s3", pid).status_code == 502
    assert accounts.balance("s3") == before
    stylist_.pieces = FakeStylist.pieces
    drawer.fail = True
    look_id = _style("s3", pid).json()["looks"][0]["id"]
    assert client.get(f"/fashion/looks/{look_id}", headers=_headers("s3")).json()["pictures"]["status"] == "failed"
    assert accounts.balance("s3") == before


def test_360_view_after_approval_and_refund_if_it_fails(fakes):
    video = fakes[2]
    pid = _profile("s4")
    look_id = _style("s4", pid).json()["looks"][0]["id"]
    before = accounts.balance("s4")
    url = f"/fashion/looks/{look_id}/spin"
    assert client.post(url, json={"seconds": 3}, headers=_headers("s4")).status_code == 422
    video.fail = True
    client.post(url, json={"seconds": 8}, headers=_headers("s4"))
    assert accounts.balance("s4") == before
    video.fail = False
    client.post(url, json={"seconds": 8}, headers=_headers("s4"))
    look = client.get(f"/fashion/looks/{look_id}", headers=_headers("s4")).json()
    assert look["spin"]["status"] == "done" and look["liked"]
    assert accounts.balance("s4") == before - accounts.walkthrough_cost(8)
    client.post(url, json={"seconds": 8}, headers=_headers("s4"))  # asking again is free
    assert accounts.balance("s4") == before - accounts.walkthrough_cost(8)
    assert client.get(f"/fashion/looks/{look_id}/media/spin.mp4", headers=_headers("s4")).content == b"mp4-bytes"


def test_deleting_the_profile_removes_looks_and_files(fakes):
    from app.fashion import looks

    pid = _profile("s5")
    look_id = _style("s5", pid).json()["looks"][0]["id"]
    assert looks.folder("s5", look_id).exists()
    assert client.delete(f"/fashion/profiles/{pid}", headers=_headers("s5")).status_code == 204
    assert not looks.folder("s5", look_id).exists()
    assert client.get(f"/fashion/looks/{look_id}", headers=_headers("s5")).status_code == 404
