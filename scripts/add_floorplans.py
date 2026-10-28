"""Wire floor plans to 3D into the existing app. Run once from the repo root:

    python scripts/add_floorplans.py

Safe to run twice: each step checks whether it has already been done. Anything it can't find
is reported so you can do that step by hand. Review the changes with `git diff` afterwards.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
done, manual = [], []


def edit(path: str, marker: str, change, description: str, how: str) -> None:
    file = ROOT / path
    if not file.exists():
        manual.append(f"{path} not found. {how}")
        return
    text = file.read_text(encoding="utf-8")
    if marker in text:
        done.append(f"{description} (already done)")
        return
    new = change(text)
    if new is None or new == text:
        manual.append(f"{path}: couldn't find where to {description.lower()}. {how}")
        return
    file.write_text(new, encoding="utf-8")
    done.append(description)


# 1. Engine exports
edit(
    "packages/engine/src/atelier_engine/__init__.py",
    "from .floorplan import",
    lambda t: t.rstrip("\n")
    + "\n\nfrom .floorplan import (  # noqa: E402\n"
    "    KINDS as ROOM_KINDS, Door, FloorplanError, Layout, Room, build_floorplan_prompt, clean_layout,\n"
    "    guess_kind, parse_floorplan, read_floorplan,\n"
    ")\n\n__all__ += [\n"
    '    "ROOM_KINDS", "Door", "FloorplanError", "Layout", "Room", "build_floorplan_prompt", "clean_layout",\n'
    '    "guess_kind", "parse_floorplan", "read_floorplan",\n'
    "]\n",
    "Export floor plan reading from the engine",
    "Add the floorplan imports to the engine's __init__.py.",
)

# 2. API routes
edit(
    "apps/api/app/main.py",
    "app.floorplans",
    lambda t: t.rstrip("\n")
    + "\n\n\n# ---------- floor plans to 3D (decision 003) ----------\n\n"
    "from app.floorplans import build_router as _floorplans_router  # noqa: E402\n\n"
    "app.include_router(_floorplans_router(signed_in=signed_in, charge=_charge, storage_dir=STORAGE_DIR))\n",
    "Mount the floor plan API routes",
    "Append the include_router lines from docs/floorplans.md to main.py.",
)

# 3. Navigation link
def add_nav(text: str):
    text = text.replace('current?: "design" | "projects" | "studio"', 'current?: "design" | "projects" | "studio" | "floorplans"')
    anchor = '        Studio\n      </Link>\n'
    if anchor not in text or '"floorplans"' not in text:
        return None
    link = (
        '      <Link href="/floorplans" className={`account__link${current === "floorplans" ? " is-current" : ""}`}>\n'
        "        Floor plans\n"
        "      </Link>\n"
    )
    return text.replace(anchor, anchor + link, 1)


edit(
    "apps/web/components/AccountBar.tsx",
    'href="/floorplans"',
    add_nav,
    "Add a Floor plans link to the account bar",
    'Add "floorplans" to the current prop type and a <Link href="/floorplans"> next to Studio.',
)

# 4. three.js
package = ROOT / "apps/web/package.json"
if package.exists():
    data = json.loads(package.read_text(encoding="utf-8"))
    if "three" in data.get("dependencies", {}):
        done.append("Add three.js to the web app (already done)")
    else:
        data.setdefault("dependencies", {})["three"] = "^0.169.0"
        data.setdefault("devDependencies", {})["@types/three"] = "^0.169.0"
        package.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        done.append("Add three.js to the web app")
else:
    manual.append("apps/web/package.json not found. Run: npm install three@^0.169.0 && npm install -D @types/three@^0.169.0")

# 5. Settings
edit(
    "apps/api/.env.example",
    "ATELIER_CREDITS_FLOORPLAN",
    lambda t: t.rstrip("\n")
    + "\n\n# Floor plans to 3D\n"
    "# Credits charged to read a floor plan (refunded if it fails). Editing afterwards is free.\n"
    "ATELIER_CREDITS_FLOORPLAN=2\n"
    "# Optional: a stronger vision model just for plans, which have small print.\n"
    "# Leave empty to use OPENAI_VISION_MODEL.\n"
    "OPENAI_FLOORPLAN_MODEL=\n",
    "Add floor plan settings to .env.example",
    "Add ATELIER_CREDITS_FLOORPLAN and OPENAI_FLOORPLAN_MODEL to .env.example.",
)

for line in done:
    print(f"  done    {line}")
for line in manual:
    print(f"  BY HAND {line}")
sys.exit(1 if manual else 0)
