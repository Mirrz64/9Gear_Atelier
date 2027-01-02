"""Signed agreements: a dated copy of exactly what a client agreed to when they approved a proposal.

Records are only ever added to. Reopening an approval marks the record as withdrawn but keeps it. The client's
identity is not checked: anyone with the proposal link can sign, the same trust as the approval itself."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from pathlib import Path

from atelier_engine import client_view

_lock = threading.Lock()


def document(design_id: str, quote: dict | None, studio: dict) -> dict | None:
    """What the client is asked to agree to, or None when there is no priced quote to sign."""
    if not quote or not quote.get("lines"):
        return None
    seen = client_view(quote)
    for key in ("updated_at", "design_id"):
        seen.pop(key, None)
    return {
        "design_id": design_id,
        "studio": {k: studio.get(k, "") for k in ("business_name", "email", "phone")},
        "terms": studio.get("terms", ""),
        "quote": seen,
    }


def fingerprint(doc: dict) -> str:
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _path(folder: Path) -> Path:
    return folder / "contracts.json"


def history(folder: Path) -> list[dict]:
    """Every signed record, oldest first. A damaged file raises, so it is never silently overwritten."""
    path = _path(folder)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def sign(folder: Path, doc: dict, name: str) -> dict:
    with _lock:
        records = history(folder)
        record = {
            "id": uuid.uuid4().hex[:12], "name": name, "signed_at": time.time(),
            "fingerprint": fingerprint(doc), "document": doc, "withdrawn_at": None,
        }
        _path(folder).write_text(json.dumps([*records, record], indent=2), encoding="utf-8")
    return record


def withdraw(folder: Path) -> None:
    with _lock:
        records = history(folder)
        if records and records[-1]["withdrawn_at"] is None:
            records[-1]["withdrawn_at"] = time.time()
            _path(folder).write_text(json.dumps(records, indent=2), encoding="utf-8")
