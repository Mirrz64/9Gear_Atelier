"""Read a floor plan image into a layout of rooms that can be built in 3D.

A vision model reads the plan into rooms (axis-aligned rectangles in metres), the floors they
sit on and the doors between them. The same cleaning runs on the model's reply and on layouts a
user has edited, so the 3D viewer only ever receives sane numbers.

Coordinates: x runs left to right and z runs top to bottom, as the plan is drawn. All floors
share one origin, so a room drawn above another lines up with it in 3D. See docs/decisions/003.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

from PIL import Image

from .inventory import Analyst

KINDS = ("living", "bedroom", "kitchen", "bathroom", "circulation", "storage", "garage", "outdoor", "other")
DEFAULT_FLOOR_NAMES = ("Ground floor", "First floor", "Second floor", "Third floor", "Fourth floor", "Fifth floor")
OUTSIDE = "outside"

MAX_FLOORS = 6
MAX_ROOMS = 60
MAX_DOORS = 200
MAX_EXTENT = 80.0  # metres; nothing in a home or venue plan is bigger
MIN_SIDE = 0.3
DEFAULT_CEILING = 2.4
LAYOUT_VERSION = 2  # 2 adds windows, door positions and furniture; version 1 layouts still load

WALLS = ("n", "s", "w", "e")  # north is the top of the plan
DEFAULT_DOOR_WIDTH = 0.85
DEFAULT_WINDOW_WIDTH = 1.2
MAX_WINDOWS = 200
MAX_FURNITURE = 300
MIN_FURNITURE_SIDE = 0.1
MAX_FURNITURE_SIDE = 6.0
FURNITURE_TYPES = (
    "bed", "bedside_table", "wardrobe", "dresser", "desk", "chair", "armchair", "sofa", "coffee_table",
    "tv_unit", "dining_table", "dining_chair", "bookshelf", "kitchen_counter", "rug", "plant", "lamp", "other",
)

# Names that tell us the kind when the model leaves it out or uses its own word.
_KIND_HINTS = (
    ("bathroom", ("bath", "en-suite", "ensuite", "en suite", "shower", "wc", "toilet", "cloak")),
    ("bedroom", ("bed", "nursery", "dressing")),
    ("kitchen", ("kitchen", "utility", "pantry", "scullery")),
    ("circulation", ("hall", "landing", "stair", "porch", "corridor", "entrance", "lobby", "vestibule")),
    ("storage", ("cupboard", "cup", "store", "closet", "wardrobe", "airing", "a/c", "loft")),
    ("garage", ("garage", "carport", "workshop")),
    ("outdoor", ("garden", "patio", "terrace", "balcony", "deck", "yard")),
    ("living", ("lounge", "living", "sitting", "reception", "dining", "study", "office", "family",
                "conservatory", "snug", "playroom", "ballroom", "hall space", "function")),
)


class FloorplanError(Exception):
    """The plan could not be read into a usable layout."""


@dataclass
class Room:
    id: str
    name: str
    floor: int
    kind: str
    x: float
    z: float
    w: float
    d: float
    dims_label: str | None = None


@dataclass
class Door:
    floor: int
    a: str
    b: str  # another room id on the same floor, or "outside"
    wall: str | None = None      # which wall of room `a` it is in; None = placed by rule
    offset: float | None = None  # metres from the wall's start (west or north end) to the door's centre
    width: float = DEFAULT_DOOR_WIDTH


@dataclass
class Window:
    floor: int
    room: str
    wall: str
    offset: float  # metres from the wall's start (west or north end) to the window's centre
    width: float = DEFAULT_WINDOW_WIDTH


@dataclass
class Furniture:
    """A piece of furniture. x and z are the top-left corner of its footprint measured from the top-left
    corner of its room, and w and d are the footprint's size as seen from above (already turned, so no
    rotation maths is needed to draw or check it). `rotation` is the way the front faces, in degrees:
    0 faces the bottom of the plan, 90 faces left, 180 faces the top, 270 faces right."""
    id: str
    room: str
    type: str
    x: float
    z: float
    w: float
    d: float
    rotation: int = 0
    name: str = ""


@dataclass
class Layout:
    floors: list[str]
    rooms: list[Room]
    doors: list[Door] = field(default_factory=list)
    ceiling_height: float = DEFAULT_CEILING
    notes: str = ""
    version: int = LAYOUT_VERSION
    windows: list[Window] = field(default_factory=list)
    furniture: list[Furniture] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def build_floorplan_prompt() -> str:
    kinds = ", ".join(KINDS)
    return f"""You are reading an architectural floor plan so it can be rebuilt as a 3D model.
Return JSON only, in exactly this shape:
{{
  "floors": ["Ground floor", "First floor"],
  "rooms": [
    {{"id": "lounge", "name": "Lounge", "floor": 0, "kind": "living",
      "x": 3.9, "z": 2.5, "w": 4.06, "d": 4.82, "dims_label": "4.82m x 4.06m"}}
  ],
  "doors": [{{"a": "hall", "b": "lounge"}}, {{"a": "hall", "b": "outside"}}],
  "notes": "Anything uncertain, in one or two sentences."
}}

Rules:
- Units are metres. x runs left to right and z runs top to bottom, as the plan is drawn.
- All floors share one origin (0, 0): the top-left corner of the ground floor's outline. Place every
  upper-floor room where it sits over the floor below, so stacked rooms have matching x and z.
- "floor" is the index into "floors", lowest floor first. List every floor shown.
- Every room is a rectangle: x and z are its top-left corner, w its width along x, d its depth along z.
  Approximate an L-shaped room by its main rectangle.
- Use the printed measurements for sizes. Printed labels may list width or depth first, so match
  each number to the room's proportions in the drawing. Use the drawing to estimate sizes that are
  not printed, keeping walls that rooms share in the same place so neighbouring rooms touch.
- An upper floor is often smaller than the ground floor (over a garage, extension or porch it may
  not extend). Keep its rooms where they really sit rather than moving them to x = 0.
- Include halls, landings, stairs, porches, cupboards and garages, not just main rooms.
- "kind" is one of: {kinds}.
- "dims_label" is the room's measurement exactly as printed, or null if none is printed.
- "id" is a short lowercase slug, unique across the whole plan.
- "doors" lists door openings between two rooms on the same floor, or between a room and "outside".
- Do not invent rooms that are not on the plan. If the plan has no measurements, estimate from
  typical room sizes and say so in "notes".
"""


def _text(value, limit: int = 80) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()[:limit]


def _number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:40]


def guess_kind(name: str) -> str:
    lowered = name.lower()
    for kind, hints in _KIND_HINTS:
        if any(hint in lowered for hint in hints):
            return kind
    return "other"


def wall_length(room: Room, wall: str) -> float:
    return room.w if wall in ("n", "s") else room.d


def _opening_width(entry: dict, default: float, lo: float, hi: float) -> float:
    width = _number(entry.get("width"))
    return default if width is None else round(min(max(width, lo), hi), 2)


def _opening_position(entry: dict, room: Room) -> tuple[str | None, float | None]:
    """A door or window's wall and offset along it, or (None, None) when either is missing or doesn't
    sit on that wall, so a bad edit falls back to the rule-based position instead of floating in space."""
    wall = _text(entry.get("wall"), 2).lower()[:1]
    offset = _number(entry.get("offset"))
    if wall not in WALLS or offset is None:
        return None, None
    half = _opening_width(entry, DEFAULT_DOOR_WIDTH, 0.5, 3.5) / 2
    if offset - half < -0.05 or offset + half > wall_length(room, wall) + 0.05:
        return None, None
    return wall, round(offset, 2)


def _lookup(by_key: dict, value) -> Room | None:
    key = _text(value, 60).lower()
    return by_key.get(key) or by_key.get(_slug(key))


def _clean_windows(raw, by_key: dict) -> list[Window]:
    windows: list[Window] = []
    seen: set[tuple] = set()
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            continue
        room = _lookup(by_key, entry.get("room"))
        wall = _text(entry.get("wall"), 2).lower()[:1]
        offset = _number(entry.get("offset"))
        if room is None or wall not in WALLS or offset is None:
            continue
        width = _opening_width(entry, DEFAULT_WINDOW_WIDTH, 0.3, 6.0)
        if width > wall_length(room, wall):
            continue
        # keep the window on its wall instead of dropping it, so a slightly wrong offset is forgiven
        offset = min(max(offset, width / 2), wall_length(room, wall) - width / 2)
        key = (room.id, wall, round(offset, 1))
        if key in seen:
            continue
        seen.add(key)
        windows.append(Window(floor=room.floor, room=room.id, wall=wall, offset=round(offset, 2), width=width))
        if len(windows) >= MAX_WINDOWS:
            break
    return windows


def _clean_furniture(raw, by_key: dict) -> list[Furniture]:
    pieces: list[Furniture] = []
    used: set[str] = set()
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            continue
        room = _lookup(by_key, entry.get("room"))
        x, z, w, d = (_number(entry.get(key)) for key in ("x", "z", "w", "d"))
        if room is None or None in (x, z, w, d):
            continue
        if not (MIN_FURNITURE_SIDE <= w <= MAX_FURNITURE_SIDE and MIN_FURNITURE_SIDE <= d <= MAX_FURNITURE_SIDE):
            continue
        if w > room.w + 0.05 or d > room.d + 0.05:
            continue  # bigger than the room it claims to be in
        x, z = min(max(x, 0.0), max(room.w - w, 0.0)), min(max(z, 0.0), max(room.d - d, 0.0))

        kind = _text(entry.get("type"), 30).lower().replace(" ", "_").replace("-", "_")
        kind = kind if kind in FURNITURE_TYPES else "other"
        rotation = _number(entry.get("rotation"))
        rotation = int(round((rotation or 0) / 90.0)) % 4 * 90

        base = _slug(_text(entry.get("id"), 40)) or f"{room.id}-{kind}"
        piece_id, n = base, 2
        while piece_id in used:
            piece_id, n = f"{base}-{n}", n + 1
        used.add(piece_id)
        pieces.append(Furniture(
            id=piece_id, room=room.id, type=kind, x=round(x, 2), z=round(z, 2), w=round(w, 2), d=round(d, 2),
            rotation=rotation, name=_text(entry.get("name"), 60),
        ))
        if len(pieces) >= MAX_FURNITURE:
            break
    return pieces


def clean_layout(data) -> Layout:
    """Validate and tidy a layout, from the model or from a user's edits."""
    if not isinstance(data, dict) or not isinstance(data.get("rooms"), list):
        raise FloorplanError("The floor plan came back without any rooms.")

    floors = [_text(f, 40) for f in data.get("floors") or [] if _text(f, 40)][:MAX_FLOORS]

    rooms: list[Room] = []
    used_ids: set[str] = set()
    for entry in data["rooms"]:
        if not isinstance(entry, dict):
            continue
        name = _text(entry.get("name"), 60)
        x, z, w, d = (_number(entry.get(key)) for key in ("x", "z", "w", "d"))
        if not name or None in (x, z, w, d):
            continue
        if w < MIN_SIDE or d < MIN_SIDE or w > MAX_EXTENT or d > MAX_EXTENT:
            continue
        if not (-MAX_EXTENT <= x <= MAX_EXTENT and -MAX_EXTENT <= z <= MAX_EXTENT):
            continue

        floor_number = _number(entry.get("floor"))
        floor = min(max(int(floor_number) if floor_number is not None else 0, 0), MAX_FLOORS - 1)

        kind = _text(entry.get("kind"), 20).lower()
        if kind not in KINDS:
            kind = guess_kind(name)

        base = _slug(_text(entry.get("id"), 40)) or _slug(name) or "room"
        room_id, n = base, 2
        while room_id in used_ids or room_id == OUTSIDE:
            room_id, n = f"{base}-{n}", n + 1
        used_ids.add(room_id)

        label = _text(entry.get("dims_label"), 40)
        rooms.append(
            Room(
                id=room_id, name=name[0].upper() + name[1:], floor=floor, kind=kind,
                x=round(x, 2), z=round(z, 2), w=round(w, 2), d=round(d, 2),
                dims_label=None if label.lower() in {"", "null", "none", "n/a"} else label,
            )
        )
        if len(rooms) >= MAX_ROOMS:
            break

    if not rooms:
        raise FloorplanError("No rooms could be read from this plan.")

    needed = max(r.floor for r in rooms) + 1
    while len(floors) < needed:
        floors.append(DEFAULT_FLOOR_NAMES[len(floors)])

    # Doors may name rooms by id or by name; both resolve to ids on the same floor.
    by_key: dict[str, Room] = {}
    for room in rooms:
        by_key.setdefault(room.id, room)
        by_key.setdefault(room.name.lower(), room)
    doors: list[Door] = []
    seen: set[tuple] = set()
    for entry in data.get("doors") or []:
        if not isinstance(entry, dict):
            continue
        a_key, b_key = _text(entry.get("a"), 60).lower(), _text(entry.get("b"), 60).lower()
        a = by_key.get(a_key) or by_key.get(_slug(a_key))
        if b_key == OUTSIDE and a is None:
            continue
        if a_key == OUTSIDE:
            a, b_key = by_key.get(b_key) or by_key.get(_slug(b_key)), OUTSIDE
            if a is None:
                continue
        if a is None:
            continue
        if b_key == OUTSIDE:
            b_id = OUTSIDE
        else:
            b = by_key.get(b_key) or by_key.get(_slug(b_key))
            if b is None or b.id == a.id or b.floor != a.floor:
                continue
            b_id = b.id
        key = (a.floor, *sorted((a.id, b_id)))
        if key in seen:
            continue
        seen.add(key)
        wall, offset = _opening_position(entry, a)
        doors.append(Door(floor=a.floor, a=a.id, b=b_id, wall=wall, offset=offset,
                          width=_opening_width(entry, DEFAULT_DOOR_WIDTH, 0.5, 3.5)))
        if len(doors) >= MAX_DOORS:
            break

    ceiling = _number(data.get("ceiling_height"))
    ceiling = DEFAULT_CEILING if ceiling is None else min(max(ceiling, 2.0), 6.0)

    return Layout(
        floors=floors, rooms=rooms, doors=doors, ceiling_height=round(ceiling, 2),
        notes=_text(data.get("notes"), 400),
        windows=_clean_windows(data.get("windows"), by_key),
        furniture=_clean_furniture(data.get("furniture"), by_key),
    )


def _start_at_origin(layout: Layout) -> Layout:
    """Models sometimes measure from the edge of the image, so move the whole plan to start at 0, 0.

    Every floor moves by the same amount. Shifting floors separately would slide a smaller upper
    floor (one that doesn't extend over a garage or extension) onto the wrong rooms below."""
    dx, dz = min(r.x for r in layout.rooms), min(r.z for r in layout.rooms)
    for r in layout.rooms:
        r.x, r.z = round(r.x - dx, 2), round(r.z - dz, 2)
    return layout


def parse_floorplan(raw) -> Layout:
    if isinstance(raw, str):
        match = re.search(r"\{.*\}", raw.strip(), re.DOTALL)  # tolerate ```json fences or stray prose
        try:
            data = json.loads(match.group(0) if match else raw)
        except (json.JSONDecodeError, AttributeError) as exc:
            raise FloorplanError("The floor plan came back in an unreadable format.") from exc
    else:
        data = raw
    return _start_at_origin(clean_layout(data))


def read_floorplan(image: Image.Image, analyst: Analyst) -> Layout:
    plan = image.copy()
    plan.thumbnail((2000, 2000))  # plans have small print, so keep more detail than for photos
    return parse_floorplan(analyst.describe(plan, build_floorplan_prompt()))
