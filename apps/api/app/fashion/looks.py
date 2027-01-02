"""Saved looks: the suggestion, its pictures and the 360 view. Private to their owner, like everything here."""

from __future__ import annotations

import json
import logging
import shutil
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from app import accounts
from app.fashion import store, stylist

log = logging.getLogger("atelier.fashion")
STALE_SECONDS = 20 * 60  # work still "in progress" after this was lost (for example the server restarted)
MAX_LOOKS = 300


def folder(owner_id: str, look_id: str) -> Path:
    if not store._ID.match(look_id):
        raise store.FashionError("That look was not found.", 404)
    return store._owner_dir(owner_id) / "looks" / look_id


def _row(owner_id: str, look_id: str):
    with store._connect() as db:
        row = db.execute("SELECT * FROM looks WHERE id = ? AND owner_id = ?", (look_id, owner_id)).fetchone()
    if row is None:
        raise store.FashionError("That look was not found.", 404)
    return row


def _write(owner_id: str, look_id: str, change) -> None:
    """Read, change and save in one locked step, so two background jobs can't overwrite each other."""
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT data FROM looks WHERE id = ? AND owner_id = ?", (look_id, owner_id)).fetchone()
        if row is not None:
            data = json.loads(row["data"])
            change(data)
            db.execute("UPDATE looks SET data = ? WHERE id = ?", (json.dumps(data), look_id))
        db.execute("COMMIT")


def _fail(owner_id: str, look_id: str, part: str) -> None:
    """Mark one part ("pictures" or "spin") failed and give its credits back, once."""
    refund = []

    def change(data):
        job = data[part]
        if job["status"] == "working":
            job["status"] = "failed"
            refund.append(job["cost"])

    _write(owner_id, look_id, change)
    if refund:
        accounts.credit(owner_id, refund[0], "refund", look_id)


def get(owner_id: str, look_id: str) -> dict:
    data = json.loads(_row(owner_id, look_id)["data"])
    stale = [part for part in ("pictures", "spin")
             if data[part]["status"] == "working" and time.time() - data[part]["started_at"] > STALE_SECONDS]
    for part in stale:
        _fail(owner_id, look_id, part)
    row = _row(owner_id, look_id)
    return {"id": row["id"], "profile_id": row["profile_id"], "created_at": row["created_at"], **json.loads(row["data"])}


def listing(owner_id: str, profile_id: str) -> list[dict]:
    with store._connect() as db:
        rows = db.execute(
            "SELECT id FROM looks WHERE profile_id = ? AND owner_id = ? ORDER BY created_at DESC LIMIT 60",
            (profile_id, owner_id),
        ).fetchall()
    return [get(owner_id, r["id"]) for r in rows]


def listing_ids(owner_id: str, profile_id: str) -> list[str]:
    """Every look of a profile, without the limit the page listing has."""
    with store._connect() as db:
        rows = db.execute("SELECT id FROM looks WHERE profile_id = ? AND owner_id = ?", (profile_id, owner_id))
        return [r["id"] for r in rows.fetchall()]


def create(owner_id: str, profile_id: str, look_id: str, brief: dict, suggestion: dict, cost: int) -> dict:
    now = time.time()
    data = {"brief": brief, **suggestion, "liked": False,
            "pictures": {"status": "working", "cost": cost, "started_at": now},
            "spin": {"status": "none"}}
    with store._connect() as db:
        db.execute("INSERT INTO looks VALUES (?, ?, ?, ?, ?)", (look_id, profile_id, owner_id, json.dumps(data), now))
    return get(owner_id, look_id)


def new_id() -> str:
    return uuid.uuid4().hex


def count(owner_id: str) -> int:
    with store._connect() as db:
        return db.execute("SELECT COUNT(*) FROM looks WHERE owner_id = ?", (owner_id,)).fetchone()[0]


def _save(image: Image.Image, path: Path) -> None:
    image.convert("RGB").save(path, format="JPEG", quality=90)


def _tidy(owner_id: str, look_id: str) -> None:
    """If the look was deleted while its pictures were being made, don't leave files behind."""
    with store._connect() as db:
        gone = db.execute("SELECT 1 FROM looks WHERE id = ?", (look_id,)).fetchone() is None
    if gone:
        shutil.rmtree(folder(owner_id, look_id), ignore_errors=True)


def draw(owner_id: str, look_id: str, router) -> None:
    """Background job: a picture of every piece, then the person wearing them all."""
    try:
        look = get(owner_id, look_id)
        out = folder(owner_id, look_id)
        out.mkdir(parents=True, exist_ok=True)

        def picture(numbered):
            n, piece = numbered
            if piece["wardrobe_id"]:  # the person's own photo of it, copied so the look survives later changes
                with Image.open(store.photo_path(owner_id, piece["wardrobe_id"])) as own:
                    image = own.convert("RGB")
            else:
                image = router.edit(stylist.blank_card(), stylist.piece_prompt(piece)).image
            _save(image, out / f"{n}.jpg")
            return image

        with ThreadPoolExecutor(max_workers=4) as pool:
            pictures = list(pool.map(picture, enumerate(look["pieces"])))
        with Image.open(store.photo_path(owner_id, look["profile_id"])) as photo:
            worn = router.edit(photo.convert("RGB"), stylist.wear_prompt(look["pieces"]),
                               stylist.contact_sheet(pictures)).image
        _save(worn, out / "worn.jpg")
        _write(owner_id, look_id, lambda d: d["pictures"].update(status="done"))
    except Exception:
        log.exception("Could not draw look %s", look_id)
        _fail(owner_id, look_id, "pictures")
    finally:
        _tidy(owner_id, look_id)


def start_spin(owner_id: str, look_id: str, cost: int) -> bool:
    """False if a 360 view is already being made or is ready, so a double click is only paid once."""
    started = []

    def change(data):
        if data["spin"]["status"] not in ("working", "done"):
            data["liked"] = True
            data["spin"] = {"status": "working", "cost": cost, "started_at": time.time()}
            started.append(True)

    _write(owner_id, look_id, change)
    return bool(started)


def spin(owner_id: str, look_id: str, provider, seconds: int) -> None:
    try:
        out = folder(owner_id, look_id)
        with Image.open(out / "worn.jpg") as worn:
            video = provider.animate(worn.convert("RGB"), stylist.SPIN_PROMPT, seconds=seconds)
        if not video:
            raise RuntimeError("empty video")
        (out / "spin.mp4").write_bytes(video)
        _write(owner_id, look_id, lambda d: d["spin"].update(status="done"))
    except Exception:
        log.exception("Could not make the 360 view for look %s", look_id)
        _fail(owner_id, look_id, "spin")
    finally:
        _tidy(owner_id, look_id)


def delete(owner_id: str, look_id: str) -> None:
    _row(owner_id, look_id)
    for part in ("pictures", "spin"):  # refund anything still being made
        if get(owner_id, look_id)[part]["status"] == "working":
            _fail(owner_id, look_id, part)
    with store._connect() as db:
        db.execute("DELETE FROM looks WHERE id = ? AND owner_id = ?", (look_id, owner_id))
    shutil.rmtree(folder(owner_id, look_id), ignore_errors=True)
