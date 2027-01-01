"""Client feedback on a proposal: comments and an approval, stored next to the design.

The proposal link is public on purpose, so a designer can send it to a client without an account. Anyone with
the link can therefore comment or approve. That is the same trust as the link itself, so the limits here are
about spam (short comments, a cap per design) rather than identity."""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path

MAX_COMMENTS = 60
MAX_TEXT = 1000
MAX_NAME = 60
_lock = threading.Lock()


class FeedbackError(Exception):
    """A request that can't be accepted; the message is safe to show the person."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _path(folder: Path) -> Path:
    return folder / "feedback.json"


def load(folder: Path) -> dict:
    path = _path(folder)
    if not path.exists():
        return {"approval": None, "comments": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"approval": None, "comments": []}
    return {"approval": data.get("approval"), "comments": data.get("comments") or []}


def _save(folder: Path, data: dict) -> None:
    _path(folder).write_text(json.dumps(data, indent=2), encoding="utf-8")


def _text(value, limit: int) -> str:
    return re.sub(r"[ \t]+", " ", re.sub(r"\r\n?", "\n", str(value or ""))).strip()[:limit]


def summary(folder: Path) -> dict:
    """The small version shown on the designer's Projects list."""
    data = load(folder)
    unread = sum(1 for c in data["comments"] if c["side"] == "client" and not c.get("seen"))
    return {"approved": bool(data["approval"]), "comments": len(data["comments"]), "unread": unread}


def add_comment(folder: Path, side: str, name: str, text: str) -> dict:
    text = _text(text, MAX_TEXT)
    if not text:
        raise FeedbackError("Write a comment first.")
    with _lock:
        data = load(folder)
        if len(data["comments"]) >= MAX_COMMENTS:
            raise FeedbackError("This proposal has reached its comment limit. Please contact the designer directly.", 409)
        comment = {
            "id": uuid.uuid4().hex[:12], "side": side, "name": _text(name, MAX_NAME) or ("Designer" if side == "designer" else "Client"),
            "text": text, "at": time.time(), "seen": side == "designer",
        }
        data["comments"].append(comment)
        _save(folder, data)
    return comment


def approve(folder: Path, name: str, note: str) -> dict:
    name = _text(name, MAX_NAME)
    if not name:
        raise FeedbackError("Please type your name to approve.")
    with _lock:
        data = load(folder)
        if data["approval"]:
            raise FeedbackError("This design has already been approved.", 409)
        data["approval"] = {"name": name, "note": _text(note, MAX_TEXT), "at": time.time()}
        _save(folder, data)
    return data["approval"]


def reopen(folder: Path) -> None:
    with _lock:
        data = load(folder)
        data["approval"] = None
        _save(folder, data)


def mark_seen(folder: Path) -> None:
    with _lock:
        data = load(folder)
        changed = False
        for c in data["comments"]:
            if c["side"] == "client" and not c.get("seen"):
                c["seen"] = True
                changed = True
        if changed:
            _save(folder, data)
