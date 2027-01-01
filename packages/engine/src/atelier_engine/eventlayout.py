"""Lay out an event hall for a number of guests: round tables, banquet tables, theatre rows or church pews.

This is plain geometry, not a model call, so it is instant, free and repeatable. Everything is measured from the
room's top-left corner, in metres. The front of the hall (stage, altar) is the top wall. Tables are drawn with
their chairs included in the footprint, so one piece is one table and its seats."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from .floorplan import Furniture, Layout, Room, clean_layout
from .furnishing import SWING, Rect, _overlap, _room, _wall_strip, door_spots

ARRANGEMENTS = {
    "rounds": "Round tables",
    "banquet": "Long banquet tables",
    "theatre": "Theatre rows",
    "church": "Church pews",
}
EDGE = 0.6            # clear space kept along the walls
FRONT_GAP = 1.5       # clear space between the stage or altar and the first guests
TABLE_GAP = 0.9       # walking space between table footprints
CHAIR = 0.5           # width of one chair in a row
ROW_PITCH = 0.9       # depth of a chair row including leg room
PEW_DEPTH, PEW_PITCH = 0.85, 1.05
MIN_AISLE = 1.4
MAX_BLOCK = 6.0       # the longest single piece (matches the layout cleaner's limit)
MAX_SEATS_PER_TABLE = 14


@dataclass
class EventPlan:
    layout: Layout
    seated: int
    guests: int
    notes: list[str]

    @property
    def short_by(self) -> int:
        return max(0, self.guests - self.seated)


def table_footprint(seats: int) -> float:
    """Diameter of a round table with its chairs, in metres."""
    return round(1.6 + 0.1 * max(0, seats - 6), 2) + 1.0


def _blocks(width: float, unit: float, aisle: float) -> list[tuple[float, int]]:
    """Split a row of seats into blocks with aisles between them: (x offset from the left edge, seats).
    An even number of blocks keeps an aisle down the middle, and no block is longer than one piece can be."""
    for n in (2, 4, 6, 8):
        block_width = (width - (n - 1) * aisle) / n
        seats = int(block_width // unit)
        if seats >= 1 and seats * unit <= MAX_BLOCK:
            gap = (width - n * seats * unit) / (n - 1)
            return [(i * (seats * unit + gap), seats) for i in range(n)]
    return []


def plan_event_room(layout: Layout, room_id: str, guests: int, arrangement: str = "rounds", seats: int = 10,
                    stage: bool = True) -> EventPlan:
    """Replace the furniture in one room with an event layout for `guests` people."""
    room = _room(layout, room_id)
    if arrangement not in ARRANGEMENTS:
        raise ValueError(f"Choose one of: {', '.join(ARRANGEMENTS)}.")
    guests = max(1, min(int(guests), 2000))
    seats = max(4, min(int(seats), MAX_SEATS_PER_TABLE))
    notes: list[str] = []
    pieces: list[Furniture] = []
    counts: dict[str, int] = {}

    def add(kind: str, x: float, z: float, w: float, d: float, name: str, rotation: int = 0) -> Furniture:
        counts[kind] = counts.get(kind, 0) + 1
        piece = Furniture(id=f"{room.id}-{kind}-{counts[kind]}", room=room.id, type=kind, x=round(x, 2), z=round(z, 2),
                          w=round(w, 2), d=round(d, 2), rotation=rotation, name=name)
        pieces.append(piece)
        return piece

    # doors: keep their swing area and a little more free
    blocked: list[Rect] = [_wall_strip(room, wall, offset, width + 0.4, SWING + 0.5) for wall, offset, width in door_spots(layout, room)]
    free = lambda r: not any(_overlap(r, b) for b in blocked)  # noqa: E731

    top = EDGE
    if arrangement == "church":
        altar_w = min(3.0, room.w - 2 * EDGE)
        add("altar", (room.w - altar_w) / 2, EDGE, altar_w, 1.0, "Altar", 0)
        if room.w > altar_w + 2 * EDGE + 1.2:
            add("lectern", max(EDGE, (room.w - altar_w) / 2 - 1.0), EDGE, 0.6, 0.6, "Lectern", 0)
        top = EDGE + 1.0 + FRONT_GAP
    elif stage:
        stage_w = min(6.0, max(2.0, room.w - 2 * EDGE))
        stage_d = min(3.0, max(1.5, room.d * 0.2))
        add("stage", (room.w - stage_w) / 2, EDGE, stage_w, stage_d, "Stage", 0)
        top = EDGE + stage_d + FRONT_GAP

    left, right, bottom = EDGE, room.w - EDGE, room.d - EDGE
    usable_w, usable_d = right - left, bottom - top
    seated = 0

    if usable_w <= 0 or usable_d <= 0:
        notes.append("The hall is too small for this layout.")
    elif arrangement in ("rounds", "banquet"):
        if arrangement == "rounds":
            size = table_footprint(seats)
            tw, td = size, size
            label = f"Round table ({seats} seats)"
            kind = "round_table"
        else:
            tw, td = round(0.6 * math.ceil(seats / 2), 2), 0.9 + 2 * 0.55
            label = f"Banquet table ({seats} seats)"
            kind = "long_table"
        cols = max(1, int((usable_w + TABLE_GAP) // (tw + TABLE_GAP)))
        rows = max(0, int((usable_d + TABLE_GAP) // (td + TABLE_GAP)))
        needed = math.ceil(guests / seats)
        cols = min(cols, needed) if rows else cols
        used_w = cols * tw + (cols - 1) * TABLE_GAP
        x0 = left + (usable_w - used_w) / 2
        placed = 0
        for r in range(rows):
            for c in range(cols):
                if placed >= needed:
                    break
                x, z = x0 + c * (tw + TABLE_GAP), top + r * (td + TABLE_GAP)
                if free((x, z, x + tw, z + td)):
                    add(kind, x, z, tw, td, label)
                    placed += 1
        seated = placed * seats
    else:
        aisle = max(MIN_AISLE, 1.6 if arrangement == "church" else MIN_AISLE)
        blocks = _blocks(usable_w, CHAIR, aisle)
        kind, depth, pitch = ("pew", PEW_DEPTH, PEW_PITCH) if arrangement == "church" else ("chair_row", CHAIR, ROW_PITCH)
        if not blocks:
            notes.append("The hall is too narrow for rows with an aisle.")
        else:
            rows = int((usable_d - depth) // pitch) + 1 if usable_d >= depth else 0
            for r in range(max(0, rows)):
                if seated >= guests:
                    break
                z = top + r * pitch
                for offset, n in blocks:
                    x, w = left + offset, n * CHAIR
                    if seated < guests and free((x, z, x + w, z + depth)):
                        take = min(n, guests - seated)
                        if take == n:
                            add(kind, x, z, w, depth, f"{'Pew' if kind == 'pew' else 'Row'} of {n}")
                            seated += n
                        else:  # the last row is only as long as it needs to be
                            add(kind, x, z, take * CHAIR, depth, f"{'Pew' if kind == 'pew' else 'Row'} of {take}")
                            seated += take

    if seated < guests:
        notes.append(f"This hall seats about {seated} this way, {guests - seated} short of {guests}. "
                     "Try smaller tables, more seats per table, or theatre rows.")
    others = [f for f in layout.furniture if f.room != room_id]
    data = layout.to_dict()
    data["furniture"] = [vars(f) for f in others] + [vars(p) for p in pieces]
    return EventPlan(layout=clean_layout(data), seated=seated, guests=guests, notes=notes)
