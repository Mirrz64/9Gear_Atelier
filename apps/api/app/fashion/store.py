"""Fashion profiles and wardrobes.

Body photos and measurements are sensitive, so everything lives under the private data folder
(never the publicly served storage folder) and every query is scoped to one owner."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

CATEGORIES = ("top", "bottom", "dress", "traditional", "outerwear", "shoes", "bag", "accessory")
RANGES = ("womenswear", "menswear", "both")
SHOE_SYSTEMS = ("UK", "EU", "US")
OCCASIONS = ("everyday", "work", "formal", "wedding", "owambe", "party", "date", "worship", "sport", "travel")
MEASUREMENTS_CM = {  # allowed range for each, in centimetres
    "height": (100, 250), "chest": (40, 200), "waist": (40, 200), "hips": (50, 220),
    "shoulder": (25, 75), "inseam": (40, 120),
}
MAX_PROFILES = 50
MAX_ITEMS = 500  # per profile
_ID = re.compile(r"^[0-9a-f]{32}$")

_root: Path | None = None


class FashionError(Exception):
    """A request that can't be done; the message is safe to show."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def init(data_dir: Path) -> None:
    global _root
    _root = data_dir / "fashion"
    _root.mkdir(parents=True, exist_ok=True)
    with _connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, kind TEXT NOT NULL, details TEXT NOT NULL,
                consented_at REAL NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS profiles_owner ON profiles(owner_id, created_at);
            CREATE UNIQUE INDEX IF NOT EXISTS profiles_one_self ON profiles(owner_id) WHERE kind = 'self';
            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, owner_id TEXT NOT NULL, details TEXT NOT NULL,
                created_at REAL NOT NULL, updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS items_profile ON items(profile_id, created_at);
            CREATE TABLE IF NOT EXISTS looks (
                id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, owner_id TEXT NOT NULL, data TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS looks_profile ON looks(profile_id, created_at);
            """
        )


@contextmanager
def _connect():
    if _root is None:
        raise RuntimeError("fashion.store.init() has not been called")
    db = sqlite3.connect(_root / "fashion.db", timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        yield db
    finally:
        db.close()


# ---------- cleaning what people send ----------


def _text(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _choice(value, allowed: tuple, what: str, default: str) -> str:
    chosen = str(value or default)
    if chosen not in allowed:
        raise FashionError(f"{what} must be one of: {', '.join(allowed)}.")
    return chosen


def _measure(value, name: str) -> float | None:
    if value in (None, ""):
        return None
    low, high = MEASUREMENTS_CM[name]
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise FashionError(f"{name.capitalize()} must be a number in centimetres.") from None
    if not low <= number <= high:  # also refuses nan
        raise FashionError(f"{name.capitalize()} should be between {low} and {high} cm.")
    return round(number, 1)


def clean_profile(data: dict) -> dict:
    name = _text(data.get("name"), 60)
    if not name:
        raise FashionError("Give the profile a name.")
    return {
        "name": name,
        "range": _choice(data.get("range"), RANGES, "Clothing range", "both"),
        "measurements": {k: _measure((data.get("measurements") or {}).get(k), k) for k in MEASUREMENTS_CM},
        "sizes": {k: _text((data.get("sizes") or {}).get(k), 12) for k in ("top", "bottom", "dress", "shoe")},
        "shoe_system": _choice(data.get("shoe_system"), SHOE_SYSTEMS, "Shoe size system", "UK"),
        "likes": _text(data.get("likes"), 300),
        "dislikes": _text(data.get("dislikes"), 300),
    }


def clean_item(data: dict) -> dict:
    name = _text(data.get("name"), 80)
    if not name:
        raise FashionError("Give the piece a name, for example 'navy blazer'.")
    wanted = data.get("occasions") or []
    if not isinstance(wanted, list) or any(o not in OCCASIONS for o in wanted):
        raise FashionError(f"Occasions must be from: {', '.join(OCCASIONS)}.")
    return {
        "name": name,
        "category": _choice(data.get("category"), CATEGORIES, "Category", "top"),
        "colour": _text(data.get("colour"), 40),
        "brand": _text(data.get("brand"), 60),
        "size": _text(data.get("size"), 12),
        "occasions": [o for o in OCCASIONS if o in wanted],
        "notes": _text(data.get("notes"), 300),
    }


# ---------- photos ----------


def _owner_dir(owner_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "", owner_id)[:64] or "unknown"
    return _root / "photos" / safe


def photo_path(owner_id: str, record_id: str) -> Path:
    if not _ID.match(record_id):
        raise FashionError("Not found.", 404)
    return _owner_dir(owner_id) / f"{record_id}.jpg"


def save_photo(owner_id: str, record_id: str, image) -> None:
    """Re-saving the decoded picture drops camera details such as where it was taken."""
    path = photo_path(owner_id, record_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    image.save(temporary, format="JPEG", quality=90)
    temporary.replace(path)


def _version(path: Path) -> int | None:
    return path.stat().st_mtime_ns // 1_000_000 if path.exists() else None


# ---------- profiles ----------


def _profile(row, item_count: int = 0) -> dict:
    return {
        "id": row["id"], "kind": row["kind"], **json.loads(row["details"]),
        "photo_version": _version(photo_path(row["owner_id"], row["id"])),
        "item_count": item_count, "created_at": row["created_at"],
    }


def list_profiles(owner_id: str) -> list[dict]:
    with _connect() as db:
        rows = db.execute(
            "SELECT p.*, (SELECT COUNT(*) FROM items i WHERE i.profile_id = p.id) AS n FROM profiles p"
            " WHERE p.owner_id = ? ORDER BY p.kind = 'self' DESC, p.created_at", (owner_id,)
        ).fetchall()
    return [_profile(r, r["n"]) for r in rows]


def get_profile(owner_id: str, profile_id: str) -> dict:
    with _connect() as db:
        row = db.execute(
            "SELECT p.*, (SELECT COUNT(*) FROM items i WHERE i.profile_id = p.id) AS n FROM profiles p"
            " WHERE p.id = ? AND p.owner_id = ?", (profile_id, owner_id)
        ).fetchone()
    if row is None:
        raise FashionError("Profile not found.", 404)
    return _profile(row, row["n"])


def create_profile(owner_id: str, data: dict) -> dict:
    kind = _choice(data.get("kind"), ("self", "client"), "Profile type", "self")
    if data.get("adult") is not True:
        raise FashionError("Atelier for fashion is only for adults (18 or over).")
    if data.get("consent") is not True:
        raise FashionError(
            "Please confirm your client has agreed to this." if kind == "client"
            else "Please agree to Atelier storing your photo and measurements."
        )
    details = clean_profile(data)
    profile_id, now = uuid.uuid4().hex, time.time()
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT COUNT(*) FROM profiles WHERE owner_id = ?", (owner_id,)).fetchone()[0] >= MAX_PROFILES:
            db.execute("ROLLBACK")
            raise FashionError(f"You can have up to {MAX_PROFILES} profiles.", 409)
        if kind == "self" and db.execute(
            "SELECT 1 FROM profiles WHERE owner_id = ? AND kind = 'self'", (owner_id,)
        ).fetchone():
            db.execute("ROLLBACK")
            raise FashionError("You already have your own profile. Add this one as a client.", 409)
        db.execute(
            "INSERT INTO profiles VALUES (?, ?, ?, ?, ?, ?, ?)",
            (profile_id, owner_id, kind, json.dumps(details), now, now, now),
        )
        db.execute("COMMIT")
    return get_profile(owner_id, profile_id)


def update_profile(owner_id: str, profile_id: str, data: dict) -> dict:
    get_profile(owner_id, profile_id)
    details = clean_profile(data)
    with _connect() as db:
        db.execute(
            "UPDATE profiles SET details = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
            (json.dumps(details), time.time(), profile_id, owner_id),
        )
    return get_profile(owner_id, profile_id)


def delete_profile(owner_id: str, profile_id: str) -> None:
    get_profile(owner_id, profile_id)
    item_ids = [i["id"] for i in list_items(owner_id, profile_id)]
    from app.fashion import looks

    for look in looks.listing_ids(owner_id, profile_id):
        looks.delete(owner_id, look)
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM items WHERE profile_id = ? AND owner_id = ?", (profile_id, owner_id))
        db.execute("DELETE FROM profiles WHERE id = ? AND owner_id = ?", (profile_id, owner_id))
        db.execute("COMMIT")
    for record_id in [profile_id, *item_ids]:
        photo_path(owner_id, record_id).unlink(missing_ok=True)


# ---------- wardrobe ----------


def _item(row) -> dict:
    return {
        "id": row["id"], "profile_id": row["profile_id"], **json.loads(row["details"]),
        "photo_version": _version(photo_path(row["owner_id"], row["id"])), "created_at": row["created_at"],
    }


def list_items(owner_id: str, profile_id: str) -> list[dict]:
    with _connect() as db:
        rows = db.execute(
            "SELECT * FROM items WHERE profile_id = ? AND owner_id = ? ORDER BY created_at DESC", (profile_id, owner_id)
        ).fetchall()
    return [_item(r) for r in rows]


def get_item(owner_id: str, item_id: str) -> dict:
    with _connect() as db:
        row = db.execute("SELECT * FROM items WHERE id = ? AND owner_id = ?", (item_id, owner_id)).fetchone()
    if row is None:
        raise FashionError("That piece was not found.", 404)
    return _item(row)


def add_item(owner_id: str, profile_id: str, data: dict, image) -> dict:
    get_profile(owner_id, profile_id)
    details = clean_item(data)
    item_id, now = uuid.uuid4().hex, time.time()
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT COUNT(*) FROM items WHERE profile_id = ?", (profile_id,)).fetchone()[0] >= MAX_ITEMS:
            db.execute("ROLLBACK")
            raise FashionError(f"A wardrobe can hold up to {MAX_ITEMS} pieces.", 409)
        save_photo(owner_id, item_id, image)
        db.execute(
            "INSERT INTO items VALUES (?, ?, ?, ?, ?, ?)",
            (item_id, profile_id, owner_id, json.dumps(details), now, now),
        )
        db.execute("COMMIT")
    return get_item(owner_id, item_id)


def update_item(owner_id: str, item_id: str, data: dict) -> dict:
    get_item(owner_id, item_id)
    details = clean_item(data)
    with _connect() as db:
        db.execute(
            "UPDATE items SET details = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
            (json.dumps(details), time.time(), item_id, owner_id),
        )
    return get_item(owner_id, item_id)


def delete_item(owner_id: str, item_id: str) -> None:
    get_item(owner_id, item_id)
    with _connect() as db:
        db.execute("DELETE FROM items WHERE id = ? AND owner_id = ?", (item_id, owner_id))
    photo_path(owner_id, item_id).unlink(missing_ok=True)


# ---------- a person's own data: export and deletion ----------


def _looks_of(owner_id: str, profile_id: str) -> list[dict]:
    with _connect() as db:
        rows = db.execute(
            "SELECT id, data, created_at FROM looks WHERE profile_id = ? AND owner_id = ?", (profile_id, owner_id)
        ).fetchall()
    return [{"id": r["id"], "created_at": r["created_at"], **json.loads(r["data"])} for r in rows]


def export_owner(owner_id: str) -> list[dict]:
    with _connect() as db:
        consent = dict(db.execute("SELECT id, consented_at FROM profiles WHERE owner_id = ?", (owner_id,)).fetchall())
    return [
        {**p, "consented_at": consent.get(p["id"]), "wardrobe": list_items(owner_id, p["id"]),
         "looks": _looks_of(owner_id, p["id"])}
        for p in list_profiles(owner_id)
    ]


def erase_owner(owner_id: str) -> int:
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM items WHERE owner_id = ?", (owner_id,))
        db.execute("DELETE FROM looks WHERE owner_id = ?", (owner_id,))
        removed = db.execute("DELETE FROM profiles WHERE owner_id = ?", (owner_id,)).rowcount
        db.execute("COMMIT")
    shutil.rmtree(_owner_dir(owner_id), ignore_errors=True)
    return removed
