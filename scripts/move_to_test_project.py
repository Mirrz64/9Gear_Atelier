"""One-off: name each account's first studio "Test studio" and put its existing floor plans and designs
into a project called "Test projects". Nothing is moved or deleted on disk. Safe to run more than once.

    cd apps/api && python ../../scripts/move_to_test_project.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from app import projects  # noqa: E402
from app.main import STORAGE_DIR, _owner_dir, _studio  # noqa: E402

STUDIO_NAME, PROJECT_NAME = "Test studio", "Test projects"


def owned(pattern: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for path in STORAGE_DIR.glob(pattern):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("owner_id") and projects._ID.match(path.parent.name):
            found.setdefault(record["owner_id"], []).append(path.parent.name)
    return found


def main() -> None:
    designs, plans = owned("*/design.json"), owned("floorplans/*/plan.json")
    for owner in sorted(set(designs) | set(plans)):
        folder = _owner_dir(owner)
        studio = _studio(owner).to_dict()
        studio["label"] = studio["label"] or STUDIO_NAME
        (folder / "studio.json").write_text(json.dumps(studio, indent=2), encoding="utf-8")

        rows = projects.load(folder)
        placed = {i for p in rows for i in p["designs"] + p["plans"]}
        project = next((p for p in rows if p["name"] == PROJECT_NAME), None)
        loose_designs = [i for i in designs.get(owner, []) if i not in placed]
        loose_plans = [i for i in plans.get(owner, []) if i not in placed]
        if not (loose_designs or loose_plans):
            continue
        if project is None:
            project = projects.create(folder, PROJECT_NAME, projects.DEFAULT_STUDIO)
        for item in loose_designs:
            projects.add(folder, project["id"], "designs", item)
        for item in loose_plans:
            projects.add(folder, project["id"], "plans", item)
        print(f"Added {len(loose_designs)} designs and {len(loose_plans)} floor plans to '{PROJECT_NAME}'.")
    print(f"Done. Storage folder: {STORAGE_DIR}")


if __name__ == "__main__":
    main()
