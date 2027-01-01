"""Decor list: turn a finished design into an itemised list a decorator can quote from."""

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Protocol

from PIL import Image

CATEGORIES = {
    "interior": [
        "Furniture", "Lighting", "Textiles", "Wall and floor finishes", "Decor and accessories", "Plants",
    ],
    "event": [
        "Seating", "Tables and linens", "Florals", "Draping and backdrops", "Lighting",
        "Tableware and centrepieces", "Stage and signage",
    ],
}
OTHER = "Other"
MAX_ITEMS = 60
_TEXT_LIMIT = 160


class InventoryError(RuntimeError):
    """The model's answer could not be turned into a usable list."""


@dataclass
class Item:
    category: str
    name: str
    quantity: int
    details: str = ""
    size: str | None = None


@dataclass
class Inventory:
    summary: str
    items: list[Item] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"summary": self.summary, "items": [asdict(i) for i in self.items]}


class Analyst(Protocol):
    name: str

    def describe(self, image: Image.Image, prompt: str) -> str:
        """Return the model's raw JSON text for `image`."""
        ...


def build_inventory_prompt(mode: str, room_type: str, catalogue: list[str] | None = None) -> str:
    categories = CATEGORIES.get(mode, CATEGORIES["interior"]) + [OTHER]
    space = "event venue" if mode == "event" else room_type
    names = [n for n in dict.fromkeys(" ".join(str(c).split())[:60] for c in (catalogue or [])) if n][:80]
    known = ("\nThe designer keeps a catalogue with these items: " + "; ".join(names) + ".\n"
             "When something you see matches a catalogue item, use that item's exact name. Otherwise name it plainly.\n") if names else ""
    return f"""This image shows a designed {space}. List every decor and furnishing item a
professional {"event decorator" if mode == "event" else "interior designer"} would need to buy,
hire or make to recreate it, so they can prepare a quote.

Rules:
- Only list items you can actually see.
- Count visible items. For many repeated items, such as chairs or place settings, give your
  best estimate of the total visible.
- Do not list the building itself (walls, windows, doors, ceiling). Do list new finishes
  such as paint colour, wallpaper, panelling or flooring under "Wall and floor finishes"
  when they are part of the design.
- Use UK English and metric sizes. Give a size only when you can estimate it sensibly.
- Category must be one of: {", ".join(categories)}.
{known}
Reply with JSON only, in exactly this shape:
{{"summary": "one sentence describing the overall look",
  "items": [{{"category": "...", "name": "short item name", "quantity": 1,
              "details": "colour, material, finish", "size": "approx. 200 x 90 cm or null"}}]}}"""


def _text(value: object, limit: int = _TEXT_LIMIT) -> str:
    return " ".join(str(value or "").split())[:limit]


def parse_inventory(raw: str | dict, mode: str) -> Inventory:
    """Validate and tidy the model's answer. Never trust its shape blindly."""
    if isinstance(raw, str):
        text = raw.strip()
        fenced = re.search(r"\{.*\}", text, re.DOTALL)  # tolerate ```json fences or stray prose
        try:
            data = json.loads(fenced.group(0) if fenced else text)
        except (json.JSONDecodeError, AttributeError) as exc:
            raise InventoryError("The decor list came back in an unreadable format.") from exc
    else:
        data = raw
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise InventoryError("The decor list came back without any items.")

    allowed = {c.lower(): c for c in CATEGORIES.get(mode, CATEGORIES["interior"])}
    items: list[Item] = []
    for entry in data["items"]:
        if not isinstance(entry, dict):
            continue
        name = _text(entry.get("name"), 80)
        if not name:
            continue
        try:
            quantity = int(float(entry.get("quantity", 1)))
        except (TypeError, ValueError):
            quantity = 1
        size = _text(entry.get("size"), 60)
        items.append(
            Item(
                category=allowed.get(_text(entry.get("category")).lower(), OTHER),
                name=name[0].upper() + name[1:],
                quantity=min(max(quantity, 1), 1000),
                details=_text(entry.get("details")),
                size=None if size.lower() in {"", "null", "none", "n/a", "unknown"} else size,
            )
        )
        if len(items) >= MAX_ITEMS:
            break

    if not items:
        raise InventoryError("No items could be identified in this design.")

    order = list(allowed.values()) + [OTHER]
    items.sort(key=lambda i: order.index(i.category))
    return Inventory(summary=_text(data.get("summary"), 240), items=items)


def list_items(image: Image.Image, mode: str, room_type: str, analyst: Analyst, catalogue: list[str] | None = None) -> Inventory:
    small = image.copy()
    small.thumbnail((1024, 1024))  # plenty for recognising items, and cheaper
    return parse_inventory(analyst.describe(small, build_inventory_prompt(mode, room_type, catalogue)), mode)
