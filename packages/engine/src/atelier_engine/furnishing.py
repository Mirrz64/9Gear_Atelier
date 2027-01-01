"""Furnish a room: an AI proposes where furniture goes and plain code checks the proposal.

The model only suggests positions. Everything it says is cleaned (floorplan.clean_layout) and then
checked against real rules (collisions, door swings, windows, walkways, bed access). If the checks fail,
the problems are sent back and the model tries again. Pieces are never trusted just because the model
placed them. Coordinates are measured from the room's top-left corner, in metres (see floorplan.Furniture).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace

from PIL import Image, ImageDraw

from .floorplan import (
    DEFAULT_DOOR_WIDTH, FURNITURE_TYPES, OUTSIDE, FloorplanError, Furniture, Layout, Room, clean_layout,
)
from .inventory import Analyst

SWING = 0.9            # clear depth in front of a door, metres
WALKWAY = 0.5          # narrowest gap a person can pass through
BED_SIDE = 0.5         # clear strip needed beside a bed
TALL = {"wardrobe", "bookshelf"}                       # must not cover a window
FLAT = {"rug"}                                         # sits under other things
SMALL_TOP = {"lamp"}                                   # stands on other things
SURFACES = {"bedside_table", "dresser", "desk", "tv_unit", "coffee_table", "dining_table", "bookshelf",
            "kitchen_counter"}
GRID = 0.1
CUT_OFF_AREA = 1.0     # square metres of floor that people can't reach before we complain
MAX_REPAIRS = 2
KEEP_HEAD_WITHIN = 1.0   # a head this close to the wall it points at is slid to it; further away, the nearest wall wins
HEAD_GAP = 0.08        # how far a bed's head may sit from its wall and still count as "against" it
BACK_SIDE = {0: "n", 90: "e", 180: "s", 270: "w"}      # the side opposite the way the front faces
ROTATION_FOR_BACK = {v: k for k, v in BACK_SIDE.items()}


@dataclass
class Issue:
    piece: str | None
    kind: str      # outside, overlap, door, window, walkway, bed_access
    message: str


@dataclass
class Furnishing:
    layout: Layout
    issues: list[Issue] = field(default_factory=list)
    attempts: int = 1


Rect = tuple[float, float, float, float]  # x0, z0, x1, z1, room-local


def _rect(p: Furniture) -> Rect:
    return (p.x, p.z, p.x + p.w, p.z + p.d)


def _overlap(a: Rect, b: Rect, margin: float = 0.0) -> bool:
    return a[0] < b[2] - margin and b[0] < a[2] - margin and a[1] < b[3] - margin and b[1] < a[3] - margin


def _inflate(r: Rect, by: float) -> Rect:
    return (r[0] - by, r[1] - by, r[2] + by, r[3] + by)


def _room(layout: Layout, room_id: str) -> Room:
    for r in layout.rooms:
        if r.id == room_id:
            return r
    raise FloorplanError(f"No room called '{room_id}'.")


# ---------- where doors and windows are, in the room's own coordinates ----------

_OPPOSITE = {"n": "s", "s": "n", "w": "e", "e": "w"}


def _auto_wall(room: Room, other: Room | None, floor_rooms: list[Room]) -> tuple[str, float] | None:
    """The wall a door sits in when nobody placed it: the middle of the wall shared with `other`, or the
    outside edge of the building. Mirrors the rule the 3D builder uses."""
    tol = 0.15
    if other is not None:
        lo_z, hi_z = max(room.z, other.z), min(room.z + room.d, other.z + other.d)
        lo_x, hi_x = max(room.x, other.x), min(room.x + room.w, other.x + other.w)
        if abs(room.x + room.w - other.x) < tol:
            return "e", (lo_z + hi_z) / 2 - room.z
        if abs(other.x + other.w - room.x) < tol:
            return "w", (lo_z + hi_z) / 2 - room.z
        if abs(room.z + room.d - other.z) < tol:
            return "s", (lo_x + hi_x) / 2 - room.x
        if abs(other.z + other.d - room.z) < tol:
            return "n", (lo_x + hi_x) / 2 - room.x
        return None
    max_z = max(r.z + r.d for r in floor_rooms)
    min_z = min(r.z for r in floor_rooms)
    min_x = min(r.x for r in floor_rooms)
    max_x = max(r.x + r.w for r in floor_rooms)
    if abs(room.z + room.d - max_z) < tol:
        return "s", room.w / 2
    if abs(room.z - min_z) < tol:
        return "n", room.w / 2
    if abs(room.x - min_x) < tol:
        return "w", room.d / 2
    if abs(room.x + room.w - max_x) < tol:
        return "e", room.d / 2
    return None


def door_spots(layout: Layout, room: Room) -> list[tuple[str, float, float]]:
    """(wall, offset along that wall, width) for every door that opens into this room."""
    return [(wall, offset, width) for _, wall, offset, width in door_openings(layout, room)]


def door_openings(layout: Layout, room: Room) -> list[tuple[int, str, float, float]]:
    """(index in layout.doors, wall, offset along that wall, width) for every door that opens into this room."""
    floor_rooms = [r for r in layout.rooms if r.floor == room.floor]
    by_id = {r.id: r for r in layout.rooms}
    spots = []
    for index, door in enumerate(layout.doors):
        if room.id not in (door.a, door.b):
            continue
        if door.a == room.id:
            other = None if door.b == OUTSIDE else by_id.get(door.b)
            if door.wall and door.offset is not None:
                spot = (door.wall, door.offset)
            else:
                spot = _auto_wall(room, other, floor_rooms)
        else:
            a = by_id.get(door.a)
            if a is None:
                continue
            if door.wall and door.offset is not None:
                world = (a.x if door.wall in ("n", "s") else a.z) + door.offset
                spot = (_OPPOSITE[door.wall], world - (room.x if door.wall in ("n", "s") else room.z))
            else:
                spot = _auto_wall(room, a, floor_rooms)
        if spot:
            spots.append((index, spot[0], spot[1], door.width or DEFAULT_DOOR_WIDTH))
    return spots


def _wall_strip(room: Room, wall: str, offset: float, width: float, depth: float) -> Rect:
    lo, hi = offset - width / 2, offset + width / 2
    if wall == "n":
        return (lo, 0.0, hi, depth)
    if wall == "s":
        return (lo, room.d - depth, hi, room.d)
    if wall == "w":
        return (0.0, lo, depth, hi)
    return (room.w - depth, lo, room.w, hi)


# ---------- the checks ----------

def check_room(layout: Layout, room_id: str) -> list[Issue]:
    room = _room(layout, room_id)
    pieces = [f for f in layout.furniture if f.room == room_id]
    issues: list[Issue] = []
    label = lambda p: p.name or p.type.replace("_", " ")  # noqa: E731
    bounds: Rect = (0.0, 0.0, room.w, room.d)

    for p in pieces:
        r = _rect(p)
        if r[0] < -0.01 or r[1] < -0.01 or r[2] > room.w + 0.01 or r[3] > room.d + 0.01:
            issues.append(Issue(p.id, "outside", f"The {label(p)} sticks out of the room."))

    for i, a in enumerate(pieces):
        for b in pieces[i + 1:]:
            if a.type in FLAT or b.type in FLAT:
                continue
            if (a.type in SMALL_TOP and b.type in SURFACES) or (b.type in SMALL_TOP and a.type in SURFACES):
                continue
            if _overlap(_rect(a), _rect(b), margin=0.02):
                issues.append(Issue(a.id, "overlap", f"The {label(a)} overlaps the {label(b)}."))

    solid = [p for p in pieces if p.type not in FLAT and p.type not in SMALL_TOP]
    spots = door_spots(layout, room)
    for wall, offset, width in spots:
        zone = _wall_strip(room, wall, offset, width, SWING)
        for p in solid:
            if _overlap(_rect(p), zone):
                issues.append(Issue(p.id, "door", f"The {label(p)} blocks the door on the {_NAMES[wall]} wall."))

    for w in layout.windows:
        if w.room != room_id:
            continue
        strip = _wall_strip(room, w.wall, w.offset, w.width, 0.15)
        for p in pieces:
            if p.type in TALL and _overlap(_rect(p), strip):
                issues.append(Issue(p.id, "window", f"The {label(p)} covers the window on the {_NAMES[w.wall]} wall."))

    issues += _walkway_issues(room, solid, spots, label)

    beds = [p for p in pieces if p.type == "bed"]
    for p in beds:
        issues += _bed_issues(room, p, solid, label)
    if beds:
        for t in pieces:
            if t.type == "bedside_table" and not any(_at_head(b, t) for b in beds):
                issues.append(Issue(t.id, "bedside", f"The {label(t)} should stand beside the head of the bed, "
                                                      "not at its foot or away from it."))
    return issues


_NAMES = {"n": "top", "s": "bottom", "w": "left", "e": "right"}


# ---------- bed rules ----------

def _sides(r: Rect) -> dict[str, Rect]:
    return {"w": (r[0] - BED_SIDE, r[1], r[0], r[3]), "e": (r[2], r[1], r[2] + BED_SIDE, r[3]),
            "n": (r[0], r[1] - BED_SIDE, r[2], r[1]), "s": (r[0], r[3], r[2], r[3] + BED_SIDE)}


def _head_gap(room: Room, p: Furniture) -> float:
    r = _rect(p)
    return {"n": r[1], "s": room.d - r[3], "w": r[0], "e": room.w - r[2]}[BACK_SIDE.get(p.rotation, "n")]


def _bed_issues(room: Room, p: Furniture, solid: list[Furniture], label) -> list[Issue]:
    out: list[Issue] = []
    r = _rect(p)
    head = BACK_SIDE.get(p.rotation, "n")
    if _head_gap(room, p) > HEAD_GAP:
        out.append(Issue(p.id, "bed_head", f"The head of the {label(p)} must be against a wall. The head is the side "
                                           "opposite the way the bed faces (rotation 0 = head on the top wall, "
                                           "90 = right wall, 180 = bottom wall, 270 = left wall)."))

    def free(side: str) -> bool:
        s = _sides(r)[side]
        return (s[0] >= -0.01 and s[1] >= -0.01 and s[2] <= room.w + 0.01 and s[3] <= room.d + 0.01
                and not any(_overlap(s, _rect(o)) for o in solid if o is not p and o.type != "bedside_table"))

    foot = {"n": "s", "s": "n", "w": "e", "e": "w"}[head]
    longs = ["w", "e"] if head in ("n", "s") else ["n", "s"]
    across = room.w if head in ("n", "s") else room.d
    bed_across = p.w if head in ("n", "s") else p.d
    both_fit = across >= bed_across + 2 * BED_SIDE - 0.01
    open_longs = [s for s in longs if free(s)]
    if both_fit and len(open_longs) < 2:
        blocked = [_NAMES[s] for s in longs if s not in open_longs]
        out.append(Issue(p.id, "bed_access", f"The {label(p)} needs 50 cm of free floor on both long sides "
                                             f"(the {' and '.join(blocked)} side is blocked or too narrow). "
                                             "Move other furniture away from the bed, or centre the bed on its wall."))
    elif len(open_longs) + (1 if free(foot) else 0) < 2:
        out.append(Issue(p.id, "bed_access", "The bed needs 50 cm of free space beside it on at least two sides."))
    return out


def _at_head(bed: Furniture, table: Furniture) -> bool:
    """True if the table stands next to the head end of the bed (within 30 cm of its long side)."""
    r, t = _rect(bed), _rect(table)
    head = BACK_SIDE.get(bed.rotation, "n")
    reach = 0.3
    zone = {"n": (r[0] - 0.5, r[1] - 0.05, r[2] + 0.5, r[1] + 0.6), "s": (r[0] - 0.5, r[3] - 0.6, r[2] + 0.5, r[3] + 0.05),
            "w": (r[0] - 0.05, r[1] - 0.5, r[0] + 0.6, r[3] + 0.5), "e": (r[2] - 0.6, r[1] - 0.5, r[2] + 0.05, r[3] + 0.5)}[head]
    near = _overlap(t, _inflate(r, reach)) and not _overlap(t, r, margin=0.02)
    return near and _overlap(t, zone)


# ---------- tidying what the model proposed ----------

def tidy_room(layout: Layout, room_id: str) -> Layout:
    """Fix the two things models get wrong most: the bed floating away from its wall, and bedside tables
    landing at the foot. The bed is turned and slid so its head touches the nearest wall, and the first
    two bedside tables are moved to either side of the headboard. Everything else is left for the checker."""
    room = _room(layout, room_id)
    pieces = [replace(f) for f in layout.furniture]
    mine = [f for f in pieces if f.room == room_id]
    bed = next((f for f in mine if f.type == "bed"), None)
    if bed is None:
        return layout
    short, long_ = sorted((bed.w, bed.d))
    if long_ > min(room.w, room.d) and short > min(room.w, room.d):
        return layout  # the bed does not fit this room at all, leave it for the checker to report
    head = BACK_SIDE.get(bed.rotation, "n")
    if _head_gap(room, bed) > KEEP_HEAD_WITHIN:  # the model's own choice of wall is respected when it is close
        r = _rect(bed)
        gaps = {"n": r[1], "s": room.d - r[3], "w": r[0], "e": room.w - r[2]}
        head = min(gaps, key=gaps.get)
        bed.rotation = ROTATION_FOR_BACK[head]
    bed.w, bed.d = (short, long_) if head in ("n", "s") else (long_, short)
    bed.x = min(max(bed.x, 0.0), max(0.0, room.w - bed.w))
    bed.z = min(max(bed.z, 0.0), max(0.0, room.d - bed.d))
    if head == "n":
        bed.z = 0.0
    elif head == "s":
        bed.z = room.d - bed.d
    elif head == "w":
        bed.x = 0.0
    else:
        bed.x = room.w - bed.w

    tables = [f for f in mine if f.type == "bedside_table"]
    if tables and not all(_at_head(bed, t) for t in tables[:2]):
        r = _rect(bed)
        gap = 0.02
        slots = []
        for t in tables[:2]:
            if head in ("n", "s"):
                z = 0.0 if head == "n" else room.d - t.d
                slots.append([(r[0] - gap - t.w, z), (r[2] + gap, z)])
            else:
                x = 0.0 if head == "w" else room.w - t.w
                slots.append([(x, r[1] - gap - t.d), (x, r[3] + gap)])
        taken: list[Rect] = []
        for t, options in zip(tables[:2], slots):
            options = [o for o in options if o[0] >= -0.01 and o[1] >= -0.01
                       and o[0] + t.w <= room.w + 0.01 and o[1] + t.d <= room.d + 0.01]
            options = [o for o in options if not any(_overlap((o[0], o[1], o[0] + t.w, o[1] + t.d), q) for q in taken)]
            if options:
                t.x, t.z = min(options, key=lambda o: abs(o[0] - t.x) + abs(o[1] - t.z))
                taken.append(_rect(t))
    return replace(layout, furniture=pieces)


def _walkway_issues(room: Room, solid: list[Furniture], spots, label) -> list[Issue]:
    """Can a person get from every door to every other door, and is any big part of the floor cut off?"""
    nx, nz = max(1, round(room.w / GRID)), max(1, round(room.d / GRID))
    inflated = [_inflate(_rect(p), WALKWAY / 2) for p in solid]

    def free(ix: int, iz: int) -> bool:
        cx, cz = (ix + 0.5) * GRID, (iz + 0.5) * GRID
        return not any(r[0] < cx < r[2] and r[1] < cz < r[3] for r in inflated)

    cells = {(ix, iz) for ix in range(nx) for iz in range(nz) if free(ix, iz)}

    def cell_at(wall: str, offset: float) -> tuple[int, int]:
        inset = GRID * 1.5
        x, z = {"n": (offset, inset), "s": (offset, room.d - inset),
                "w": (inset, offset), "e": (room.w - inset, offset)}[wall]
        return min(max(int(x / GRID), 0), nx - 1), min(max(int(z / GRID), 0), nz - 1)

    entries = [cell_at(w, o) for w, o, _ in spots]
    issues: list[Issue] = []
    if not entries:
        return issues
    seen, stack = set(), [entries[0]] if entries[0] in cells else []
    seen.update(stack)
    while stack:
        ix, iz = stack.pop()
        for n in ((ix + 1, iz), (ix - 1, iz), (ix, iz + 1), (ix, iz - 1)):
            if n in cells and n not in seen:
                seen.add(n)
                stack.append(n)
    if any(e not in seen for e in entries):
        issues.append(Issue(None, "walkway", "There is no clear path (50 cm wide) between the doors."))
    # Floor that nobody can reach, measured on the uninflated floor so a narrow gap behind a wardrobe is ignored
    stranded = sum(1 for ix in range(nx) for iz in range(nz) if (ix, iz) in cells and (ix, iz) not in seen)
    if stranded * GRID * GRID > CUT_OFF_AREA:
        issues.append(Issue(None, "walkway", "Part of the room is cut off by furniture."))
    return issues


def check_layout(layout: Layout) -> list[Issue]:
    issues: list[Issue] = []
    for room_id in sorted({f.room for f in layout.furniture}):
        issues += check_room(layout, room_id)
    return issues


# ---------- asking the model ----------

def _clean(value, limit: int) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s,.'&/-]", "", str(value or ""))).strip()[:limit]


def room_sketch(layout: Layout, room_id: str, px_per_m: int = 100) -> Image.Image:
    """A plain top-down drawing of the room with its doors, windows and any furniture, for the model to see."""
    room = _room(layout, room_id)
    pad = 50
    img = Image.new("RGB", (int(room.w * px_per_m) + pad * 2, int(room.d * px_per_m) + pad * 2), "white")
    draw = ImageDraw.Draw(img)
    box = lambda r: tuple(pad + v * px_per_m for v in r)  # noqa: E731
    draw.rectangle(box((0, 0, room.w, room.d)), outline="black", width=5, fill=(246, 244, 240))
    for wall, offset, width in door_spots(layout, room):
        draw.rectangle(box(_wall_strip(room, wall, offset, width, 0.08)), fill=(160, 100, 40))
    for w in layout.windows:
        if w.room == room_id:
            draw.rectangle(box(_wall_strip(room, w.wall, w.offset, w.width, 0.08)), fill=(70, 130, 220))
    for p in layout.furniture:
        if p.room == room_id:
            x0, z0, x1, z1 = box(_rect(p))
            draw.rectangle((x0, z0, x1, z1), outline=(90, 90, 90), width=2)
            draw.text((x0 + 3, z0 + 3), p.type.replace("_", " "), fill=(60, 60, 60))
    mid = pad + room.w * px_per_m / 2, pad + room.d * px_per_m / 2
    draw.text((mid[0], 18), "TOP (north)", fill="black")
    draw.text((mid[0], img.height - 30), "BOTTOM (south)", fill="black")
    draw.text((8, mid[1]), "LEFT", fill="black")
    draw.text((img.width - 40, mid[1]), "RIGHT", fill="black")
    return img


def build_furnish_prompt(layout: Layout, room_id: str, style: str, issues: list[Issue] | None = None,
                          from_picture: bool = False) -> str:
    room = _room(layout, room_id)
    doors = ", ".join(f"{_NAMES[w]} wall at {o:.2f} m ({wd:.2f} m wide)" for w, o, wd in door_spots(layout, room)) or "none"
    windows = ", ".join(
        f"{_NAMES[w.wall]} wall at {w.offset:.2f} m ({w.width:.2f} m wide)" for w in layout.windows if w.room == room_id
    ) or "none"
    fixed = [f for f in layout.furniture if f.room == room_id]
    problems = ""
    if issues:
        problems = "\nYour last attempt had these problems. Fix every one and keep what was fine:\n" + "\n".join(
            f"- {i.message}" for i in issues) + "\n"
    if from_picture:
        intro = """The attached picture is a finished design of one room, seen from a normal eye-level view.
Work out where each piece of furniture you can see stands on the floor plan of that room, seen from above,
and list it. Positions from a picture are estimates, so place each piece against the wall or in the part of
the room where it appears. The picture does not say which wall the camera faces; choose the turn that best
matches the doors and windows listed below (a window or door you can see must sit on the wall that has one).
List only furniture you can actually see, with realistic sizes; do not invent extra pieces."""
    else:
        intro = """You are laying out furniture in one room, seen from above. The attached drawing shows the room
(brown = doors, blue = windows, grey boxes = furniture already placed)."""
    return f"""{intro}

Room: "{room.name}", a {room.kind} that is {room.w:.2f} m wide (left to right) and {room.d:.2f} m deep (top to bottom).
Style: {_clean(style, 80) or "modern"}.
Doors: {doors}. Windows: {windows}.
Furniture already placed: {len(fixed)} pieces.{problems}
Return JSON only, in exactly this shape:
{{"furniture": [{{"type": "bed", "name": "Double bed", "x": 2.1, "z": 0.0, "w": 1.6, "d": 2.0, "rotation": 180}}]}}

Rules:
- Metres. x and z are the top-left corner of each piece, measured from the room's top-left corner. w is its
  width left to right and d its depth top to bottom as drawn, so a piece turned a quarter-turn swaps w and d.
- Every piece must sit fully inside the room (0 <= x, x + w <= {room.w:.2f}; 0 <= z, z + d <= {room.d:.2f}).
- "rotation" is the way the front faces: 0 bottom of the drawing, 90 left, 180 top, 270 right.
- "type" is one of: {", ".join(FURNITURE_TYPES)}.
- Use realistic sizes (a double bed is about 1.6 x 2.0 m, a three-seat sofa about 2.1 x 0.9 m).
- Keep 90 cm clear in front of every door and 50 cm for walking between pieces. Do not cover windows with
  wardrobes or bookcases.
- Beds: the head is the side opposite the way the bed faces, and it must touch a wall. Head on the top wall
  = rotation 0, right wall = 90, bottom wall = 180, left wall = 270. Centre the bed on that wall when you can,
  and keep 50 cm of free floor on BOTH long sides so both people can get in. Prefer a wall without a door or window.
- Bedside tables go one on each side of the head of the bed, against the same wall, touching or within 5 cm
  of the bed. Never put them at the foot.
- Wardrobes, dressers and desks stand against a wall that is NOT the bed's side, and never within 50 cm of the
  bed's long sides. Keep furniture on the walls and leave the middle of the room open to walk in.
- Furnish the room for its purpose; do not crowd it. Lamps may sit on tables; rugs may sit under other pieces.
- Return the complete list for this room, including any pieces already placed that you want to keep.
"""


def _merge(layout: Layout, room_id: str, reply: str) -> Layout:
    match = re.search(r"\{.*\}", reply.strip(), re.DOTALL)
    try:
        data = json.loads(match.group(0) if match else reply)
        items = data["furniture"]
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as exc:
        raise FloorplanError("The furniture suggestion came back in an unreadable format.") from exc
    if not isinstance(items, list):
        raise FloorplanError("The furniture suggestion came back in an unreadable format.")
    current = layout.to_dict()
    others = [f for f in current["furniture"] if f["room"] != room_id]
    proposed = [dict(i, room=room_id) for i in items if isinstance(i, dict)]
    current["furniture"] = others + proposed
    return clean_layout(current)


def _furnish_loop(layout: Layout, room_id: str, ask) -> Furnishing:
    """Ask for a furnished room, check it, and send any problems back up to MAX_REPAIRS times.
    Returns the best attempt with whatever issues remain, so the person can fix those by hand.
    `ask(working_layout, issues)` returns the model's raw reply."""
    _room(layout, room_id)
    best: Furnishing | None = None
    issues: list[Issue] | None = None
    working = layout  # after a failed attempt the model sees its own attempt and the problems with it
    for attempt in range(1, MAX_REPAIRS + 2):
        reply = ask(working, issues)
        try:
            candidate = tidy_room(_merge(working, room_id, reply), room_id)
        except FloorplanError:
            if best is None and attempt > MAX_REPAIRS:
                raise
            continue
        issues = check_room(candidate, room_id)
        if best is None or len(issues) < len(best.issues):
            best = Furnishing(layout=candidate, issues=issues, attempts=attempt)
        if not issues:
            break
        working = candidate
    if best is None:
        raise FloorplanError("No furniture layout could be read for this room.")
    return best


def furnish_room(layout: Layout, room_id: str, style: str, analyst: Analyst) -> Furnishing:
    """Ask for a furnished room, check it, and send any problems back up to MAX_REPAIRS times."""
    return _furnish_loop(
        layout, room_id,
        lambda working, issues: analyst.describe(room_sketch(working, room_id), build_furnish_prompt(working, room_id, style, issues)),
    )


def furnish_from_design(layout: Layout, room_id: str, design: Image.Image, analyst: Analyst) -> Furnishing:
    """Read a finished design picture of a room and place the furniture in it on the plan. The pieces are
    estimates from a perspective view; they go through the same checks as a suggested layout and the person
    can drag them to the exact spot afterwards. Furniture already placed in this room is replaced."""
    return _furnish_loop(
        layout, room_id,
        lambda working, issues: analyst.describe(design, build_furnish_prompt(working, room_id, "", issues, from_picture=True)),
    )
