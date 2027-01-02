"""Projects: a named job that belongs to one studio and holds floor plans and photo designs.

A project only lists ids. Removing or deleting a project never deletes the work in it."""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path

DEFAULT_STUDIO = "default"
MAX_PROJECTS = 200
_ID = re.compile(r"^[a-f0-9]{32}$")
_lock = threading.RLock()


class ProjectError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _path(folder: Path) -> Path:
    return folder / "projects.json"


def load(folder: Path) -> list[dict]:
    """A damaged file raises, so it is never silently overwritten."""
    path = _path(folder)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _save(folder: Path, projects: list[dict]) -> None:
    temporary = folder / "projects.json.tmp"
    temporary.write_text(json.dumps(projects, indent=2), encoding="utf-8")
    temporary.replace(_path(folder))


def _name(value) -> str:
    name = " ".join(str(value or "").split())[:80]
    if not name:
        raise ProjectError("Give the project a name.")
    return name


def find(projects: list[dict], project_id: str) -> dict:
    for project in projects:
        if project["id"] == project_id:
            return project
    raise ProjectError("Project not found.", 404)


def create(folder: Path, name, studio_id: str) -> dict:
    with _lock:
        projects = load(folder)
        if len(projects) >= MAX_PROJECTS:
            raise ProjectError(f"You can have up to {MAX_PROJECTS} projects.", 409)
        now = time.time()
        project = {"id": uuid.uuid4().hex, "name": _name(name), "studio_id": studio_id, "status": "open",
                   "created_at": now, "updated_at": now, "designs": [], "plans": []}
        _save(folder, [*projects, project])
    return project


def update(folder: Path, project_id: str, *, name=None, studio_id: str | None = None, status: str | None = None) -> dict:
    with _lock:
        projects = load(folder)
        project = find(projects, project_id)
        if name is not None:
            project["name"] = _name(name)
        if studio_id is not None:
            project["studio_id"] = studio_id
        if status is not None:
            if status not in ("open", "finished"):
                raise ProjectError("A project is either open or finished.")
            project["status"] = status
        project["updated_at"] = time.time()
        _save(folder, projects)
    return project


def add(folder: Path, project_id: str, kind: str, item_id: str) -> dict:
    """Put a design or plan in a project. It belongs to one project at a time."""
    if kind not in ("designs", "plans") or not _ID.match(item_id):
        raise ProjectError("That item can't be added.")
    with _lock:
        projects = load(folder)
        project = find(projects, project_id)
        for other in projects:
            if item_id in other[kind]:
                other[kind].remove(item_id)
        project[kind].append(item_id)
        project["updated_at"] = time.time()
        _save(folder, projects)
    return project


def delete(folder: Path, project_id: str) -> None:
    with _lock:
        projects = load(folder)
        find(projects, project_id)
        _save(folder, [p for p in projects if p["id"] != project_id])


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def plan_design_ids(storage: Path, plan_id: str) -> set[str]:
    record = _json(storage / "floorplans" / plan_id / "plan.json")
    return {d.get("id") for photo in record.get("photos", []) for d in photo.get("designs", [])}


def for_plan(folder: Path, plan_id: str) -> dict | None:
    return next((p for p in load(folder) if plan_id in p["plans"]), None)


def for_design(folder: Path, storage: Path, design_id: str) -> dict | None:
    """A design belongs to the project that holds it, an earlier version of it, or the plan it was made for."""
    projects = load(folder)
    if not projects:
        return None
    current, seen = design_id, set()
    while current and _ID.match(current) and current not in seen:
        seen.add(current)
        for project in projects:
            if current in project["designs"] or any(current in plan_design_ids(storage, p) for p in project["plans"]):
                return project
        current = _json(storage / current / "design.json").get("parent_id")
    return None
