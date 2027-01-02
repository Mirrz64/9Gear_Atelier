"""Fashion profiles and wardrobes: private to their owner, validated, and removed on request."""

import io
import json
import time

import jwt
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

client = TestClient(app)


def _headers(who: str) -> dict:
    token = jwt.encode(
        {"sub": who, "email": f"{who}@example.com", "aud": "authenticated", "exp": time.time() + 600},
        "test-secret-for-pytest-only-0123456789", algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def _photo() -> bytes:
    out = io.BytesIO()
    exif = Image.Exif()
    exif[0x010E] = "taken at home"
    Image.new("RGB", (40, 80), "navy").save(out, format="JPEG", exif=exif)
    return out.getvalue()


def _profile(who: str, **extra) -> dict:
    body = {"kind": "self", "name": "Ada", "adult": True, "consent": True, "measurements": {"height": 170}, **extra}
    return client.post("/fashion/profiles", json=body, headers=_headers(who))


def _add_item(who: str, profile_id: str, **extra):
    details = {"name": "Navy blazer", "category": "outerwear", "occasions": ["work"], **extra}
    return client.post(
        f"/fashion/profiles/{profile_id}/items", headers=_headers(who),
        data={"details": json.dumps(details)}, files={"image": ("a.jpg", _photo(), "image/jpeg")},
    )


def test_sign_in_is_required():
    assert client.get("/fashion/profiles").status_code == 401


@pytest.mark.parametrize("change", [
    {"adult": False}, {"consent": False}, {"consent": "yes"}, {"name": " "},
    {"measurements": {"height": 20}}, {"measurements": {"waist": "nan"}}, {"range": "kids"},
])
def test_bad_profiles_are_refused(change):
    assert _profile(f"bad-{json.dumps(change)}", **change).status_code == 422


def test_one_own_profile_and_any_number_of_clients():
    assert _profile("stylist").status_code == 201
    assert _profile("stylist").status_code == 409
    assert _profile("stylist", kind="client", name="Bola").status_code == 201
    names = [p["name"] for p in client.get("/fashion/profiles", headers=_headers("stylist")).json()["profiles"]]
    assert names == ["Ada", "Bola"]


def test_photos_are_private_and_stripped_of_camera_details():
    pid = _profile("owner1").json()["id"]
    sent = client.post(f"/fashion/profiles/{pid}/photo", headers=_headers("owner1"),
                       files={"image": ("a.jpg", _photo(), "image/jpeg")})
    assert sent.status_code == 200 and sent.json()["photo_version"]
    got = client.get(f"/fashion/profiles/{pid}/photo", headers=_headers("owner1"))
    assert got.status_code == 200 and got.headers["cache-control"] == "private, no-store"
    assert not Image.open(io.BytesIO(got.content)).getexif()
    assert client.get(f"/fashion/profiles/{pid}/photo").status_code == 401
    assert client.get(f"/fashion/profiles/{pid}/photo", headers=_headers("intruder")).status_code == 404


def test_other_people_cannot_see_or_change_anything():
    pid = _profile("owner2").json()["id"]
    item = _add_item("owner2", pid).json()["id"]
    other = _headers("intruder2")
    assert client.get(f"/fashion/profiles/{pid}", headers=other).status_code == 404
    assert client.put(f"/fashion/profiles/{pid}", json={"name": "x"}, headers=other).status_code == 404
    assert client.delete(f"/fashion/profiles/{pid}", headers=other).status_code == 404
    assert client.put(f"/fashion/items/{item}", json={"name": "x"}, headers=other).status_code == 404
    assert client.delete(f"/fashion/items/{item}", headers=other).status_code == 404
    assert client.get(f"/fashion/items/{item}/photo", headers=other).status_code == 404
    assert _add_item("intruder2", pid).status_code == 404


def test_wardrobe_add_change_remove():
    pid = _profile("owner3").json()["id"]
    assert _add_item("owner3", pid, occasions=["moon"]).status_code == 422
    item = _add_item("owner3", pid).json()
    changed = client.put(f"/fashion/items/{item['id']}", headers=_headers("owner3"),
                         json={**item, "colour": "navy", "category": "traditional"}).json()
    assert (changed["colour"], changed["category"]) == ("navy", "traditional")
    assert client.delete(f"/fashion/items/{item['id']}", headers=_headers("owner3")).status_code == 204
    assert client.get(f"/fashion/profiles/{pid}", headers=_headers("owner3")).json()["wardrobe"] == []


def test_export_includes_fashion_and_account_deletion_removes_it():
    from app.fashion import store

    pid = _profile("leaver").json()["id"]
    item = _add_item("leaver", pid).json()["id"]
    exported = client.get("/me/export", headers=_headers("leaver")).json()["fashion_profiles"]
    assert exported[0]["wardrobe"][0]["id"] == item and exported[0]["consented_at"]
    photo = store.photo_path("leaver", item)
    assert photo.exists()
    gone = client.request("DELETE", "/me", json={"confirm": "DELETE"}, headers=_headers("leaver"))
    assert gone.json()["fashion_profiles_removed"] == 1
    assert not photo.exists()
    assert store.list_profiles("leaver") == []
