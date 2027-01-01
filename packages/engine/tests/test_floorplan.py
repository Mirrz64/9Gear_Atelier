import json

import pytest
from PIL import Image

from atelier_engine import (
    FloorplanError, build_floorplan_prompt, clean_layout, guess_kind, parse_floorplan, read_floorplan,
)


class FakeAnalyst:
    name = "fake"

    def __init__(self, reply):
        self.reply = reply
        self.sizes = []
        self.prompts = []

    def describe(self, image, prompt):
        self.sizes.append(image.size)
        self.prompts.append(prompt)
        return self.reply


GOOD = {
    "floors": ["Ground floor", "First floor"],
    "rooms": [
        {"id": "hall", "name": "Entrance hall", "floor": 0, "kind": "circulation",
         "x": 1.0, "z": 0.5, "w": 2.35, "d": 3.65, "dims_label": None},
        {"id": "lounge", "name": "Lounge", "floor": 0, "kind": "living",
         "x": 3.35, "z": 0.5, "w": 4.06, "d": 4.82, "dims_label": "4.82m x 4.06m"},
        {"id": "bed1", "name": "Bedroom 1", "floor": 1, "kind": "bedroom",
         "x": 0, "z": 0, "w": 4.61, "d": 3.85, "dims_label": "4.61m x 3.85m"},
    ],
    "doors": [{"a": "hall", "b": "lounge"}, {"a": "Entrance hall", "b": "outside"}],
    "notes": "Clear plan.",
}


def test_reads_a_plan():
    analyst = FakeAnalyst(json.dumps(GOOD))
    layout = read_floorplan(Image.new("RGB", (3000, 2400), "white"), analyst)
    assert layout.floors == ["Ground floor", "First floor"]
    assert [r.id for r in layout.rooms] == ["hall", "lounge", "bed1"]
    assert max(analyst.sizes[0]) == 2000
    assert "metres" in analyst.prompts[0]


def test_plan_moves_to_origin_as_one_piece():
    data = {"rooms": [
        {"id": "hall", "name": "Hall", "floor": 0, "x": 1.0, "z": 0.5, "w": 2, "d": 3},
        {"id": "lounge", "name": "Lounge", "floor": 0, "x": 3.0, "z": 0.5, "w": 4, "d": 4},
        {"id": "bed", "name": "Bedroom", "floor": 1, "x": 3.0, "z": 0.5, "w": 4, "d": 4},
    ]}
    hall, lounge, bed = parse_floorplan(data).rooms
    assert (hall.x, hall.z) == (0, 0) and (lounge.x, lounge.z) == (2, 0)
    assert (bed.x, bed.z) == (lounge.x, lounge.z)  # still directly above the lounge


def test_smaller_upper_floor_stays_over_the_right_rooms():
    # first floor only covers the kitchen side; the lounge side is single storey
    data = {"rooms": [
        {"id": "lounge", "name": "Lounge", "floor": 0, "x": 0, "z": 0, "w": 5, "d": 4},
        {"id": "kitchen", "name": "Kitchen", "floor": 0, "x": 5, "z": 0, "w": 4, "d": 4},
        {"id": "bed", "name": "Bedroom", "floor": 1, "x": 5, "z": 0, "w": 4, "d": 4},
    ]}
    rooms = {r.id: r for r in parse_floorplan(data).rooms}
    assert rooms["bed"].x == rooms["kitchen"].x == 5


def test_prompt_asks_for_one_shared_origin():
    assert "All floors share one origin" in build_floorplan_prompt()


def test_tolerates_code_fences():
    layout = parse_floorplan("```json\n" + json.dumps(GOOD) + "\n```")
    assert len(layout.rooms) == 3


def test_doors_resolve_names_and_dedupe():
    data = dict(GOOD, doors=GOOD["doors"] + [{"a": "lounge", "b": "hall"}, {"a": "outside", "b": "lounge"}])
    layout = parse_floorplan(data)
    pairs = {(d.a, d.b) for d in layout.doors}
    assert pairs == {("hall", "lounge"), ("hall", "outside"), ("lounge", "outside")}


def test_doors_between_floors_or_unknown_rooms_are_dropped():
    data = dict(GOOD, doors=[{"a": "hall", "b": "bed1"}, {"a": "hall", "b": "ballroom"}, {"a": "x", "b": "outside"}])
    assert parse_floorplan(data).doors == []


def test_bad_rooms_are_dropped_and_kinds_guessed():
    data = {
        "rooms": [
            {"name": "WC", "x": 0, "z": 0, "w": 1.2, "d": 1.5},
            {"name": "Tiny", "x": 0, "z": 0, "w": 0.1, "d": 1},
            {"name": "", "x": 0, "z": 0, "w": 2, "d": 2},
            {"name": "Huge", "x": 0, "z": 0, "w": 500, "d": 2},
            {"name": "Nan", "x": "a", "z": 0, "w": 2, "d": 2},
            {"name": "Landing", "floor": 1, "kind": "corridor", "x": 0, "z": 0, "w": 2, "d": 1},
        ]
    }
    layout = parse_floorplan(data)
    assert [(r.name, r.kind) for r in layout.rooms] == [("WC", "bathroom"), ("Landing", "circulation")]
    assert layout.floors == ["Ground floor", "First floor"]
    assert layout.ceiling_height == 2.4


def test_duplicate_ids_are_made_unique():
    data = {"rooms": [{"id": "bed", "name": "Bedroom", "x": 0, "z": 0, "w": 3, "d": 3},
                      {"id": "bed", "name": "Bedroom", "x": 3, "z": 0, "w": 3, "d": 3}]}
    assert [r.id for r in parse_floorplan(data).rooms] == ["bed", "bed-2"]


def test_user_edits_keep_their_offsets():
    data = {"rooms": [{"id": "a", "name": "Study", "x": 1.5, "z": 2, "w": 2, "d": 2}], "ceiling_height": 2.7}
    layout = clean_layout(data)
    assert (layout.rooms[0].x, layout.rooms[0].z) == (1.5, 2)
    assert layout.ceiling_height == 2.7


@pytest.mark.parametrize("reply", ["not json", "{}", '{"rooms": []}', '{"rooms": "lots"}'])
def test_unusable_replies_raise(reply):
    with pytest.raises(FloorplanError):
        parse_floorplan(reply)


def test_guess_kind():
    assert guess_kind("En-suite") == "bathroom"
    assert guess_kind("Breakfast Kitchen") == "kitchen"
    assert guess_kind("Conservatory") == "living"
    assert guess_kind("Mystery") == "other"


def test_prompt_lists_kinds():
    assert "circulation" in build_floorplan_prompt()


# ---------- layout version 2: windows, door positions, furniture ----------

ROOM = {"id": "bed", "name": "Bedroom", "floor": 0, "x": 0, "z": 0, "w": 4.0, "d": 3.0}


def test_version_1_layouts_still_load_and_are_upgraded():
    layout = clean_layout({"version": 1, "rooms": [ROOM], "doors": []})
    assert layout.version == 2
    assert layout.windows == [] and layout.furniture == []


def test_door_keeps_a_valid_wall_and_offset_and_drops_a_bad_one():
    data = {"rooms": [ROOM, dict(ROOM, id="hall", name="Hall", x=4.0)], "doors": [
        {"a": "bed", "b": "hall", "wall": "e", "offset": 1.0, "width": 0.9},
    ]}
    door = clean_layout(data).doors[0]
    assert (door.wall, door.offset, door.width) == ("e", 1.0, 0.9)

    data["doors"] = [{"a": "bed", "b": "hall", "wall": "e", "offset": 9.0}]  # off the end of a 3 m wall
    door = clean_layout(data).doors[0]
    assert (door.wall, door.offset) == (None, None)


def test_windows_are_kept_on_their_wall_and_bad_ones_dropped():
    data = {"rooms": [ROOM], "windows": [
        {"room": "Bedroom", "wall": "N", "offset": 3.9},          # too near the corner: pulled back onto the wall
        {"room": "bed", "wall": "x", "offset": 1},                 # no such wall
        {"room": "ghost", "wall": "n", "offset": 1},               # no such room
        {"room": "bed", "wall": "s", "offset": 2, "width": 20},    # wider than the wall
        {"room": "bed", "wall": "n", "offset": 3.9},               # duplicate of the first
    ]}
    windows = clean_layout(data).windows
    assert len(windows) == 1
    assert (windows[0].room, windows[0].wall, windows[0].offset, windows[0].floor) == ("bed", "n", 3.4, 0)


def test_furniture_is_cleaned():
    data = {"rooms": [ROOM], "furniture": [
        {"id": "b1", "room": "bed", "type": "Bed", "x": 3.5, "z": 0.2, "w": 1.6, "d": 2.0, "rotation": 270},
        {"room": "bed", "type": "hovercraft", "x": 0, "z": 0, "w": 1, "d": 1, "rotation": 400},
        {"room": "bed", "type": "sofa", "x": 0, "z": 0, "w": 9, "d": 1},       # bigger than the room
        {"room": "ghost", "type": "sofa", "x": 0, "z": 0, "w": 1, "d": 1},     # unknown room
        {"room": "bed", "type": "sofa", "x": 0, "z": 0, "w": 0.01, "d": 1},    # too small to be real
    ]}
    pieces = clean_layout(data).furniture
    assert len(pieces) == 2
    bed, other = pieces
    assert (bed.type, bed.rotation) == ("bed", 270)
    assert bed.x == 2.4  # slid back inside the room (4.0 - 1.6)
    assert (other.type, other.rotation) == ("other", 0)
    assert other.id == "bed-other"


def test_furniture_ids_stay_unique():
    items = [{"room": "bed", "type": "plant", "x": i * 0.5, "z": 0, "w": 0.3, "d": 0.3} for i in range(3)]
    ids = [f.id for f in clean_layout({"rooms": [ROOM], "furniture": items}).furniture]
    assert ids == ["bed-plant", "bed-plant-2", "bed-plant-3"]


def test_furniture_survives_a_save_round_trip():
    data = {"rooms": [ROOM], "furniture": [{"room": "bed", "type": "desk", "x": 0.2, "z": 0.2, "w": 1.4, "d": 0.7}],
            "windows": [{"room": "bed", "wall": "n", "offset": 2}]}
    first = clean_layout(data).to_dict()
    assert clean_layout(first).to_dict() == first


def test_furniture_stays_with_its_room_when_the_plan_moves_to_the_origin():
    data = {"rooms": [dict(ROOM, x=5, z=5)], "furniture": [{"room": "bed", "type": "sofa", "x": 1, "z": 1, "w": 2, "d": 1}]}
    layout = parse_floorplan(data)
    assert (layout.rooms[0].x, layout.rooms[0].z) == (0, 0)
    assert (layout.furniture[0].x, layout.furniture[0].z) == (1, 1)  # measured from the room, so it doesn't move


# ---------- placing rooms from boxes on the picture ----------

def boxed(**overrides):
    kitchen = {"id": "kit", "name": "Kitchen", "floor": 0, "kind": "kitchen", "box": [100, 100, 300, 300],
               "x": 9.0, "z": 9.0, "w": 4.0, "d": 4.0, "dims_label": "4m x 4m"}
    lounge = {"id": "lou", "name": "Lounge", "floor": 0, "kind": "living", "box": [100, 305, 300, 505],
              "x": 0.0, "z": 0.0, "w": 4.0, "d": 4.0, "dims_label": "4m x 4m"}
    return {"floors": ["Ground floor"], "rooms": [dict(kitchen, **overrides.get("kitchen", {})),
                                                   dict(lounge, **overrides.get("lounge", {}))], "doors": []}


def test_boxes_decide_where_rooms_sit_and_neighbours_touch():
    layout = parse_floorplan(boxed())
    kit, lou = layout.rooms
    assert (kit.x, kit.z) == (0.0, 0.0) and lou.x == 0.0  # the model's wrong x and z are ignored
    assert round(kit.z + kit.d, 2) == lou.z  # the 0.1 m gap between the boxes was closed
    assert "placed from their outlines" in layout.notes


def test_printed_size_listed_the_wrong_way_round_is_turned_to_fit_the_box():
    layout = parse_floorplan(boxed(kitchen={"box": [100, 100, 400, 300], "w": 3.0, "d": 4.5}))
    kit = layout.rooms[0]
    assert kit.w > kit.d  # the box is wider than it is tall


def test_rooms_without_a_printed_size_take_their_size_from_the_box_and_scale():
    layout = parse_floorplan(boxed(lounge={"dims_label": None}))
    assert layout.rooms[1].w == 4.0  # 200 units * 0.02 m per unit


def test_each_floor_starts_at_the_origin():
    data = boxed()
    for room in data["rooms"]:
        room["floor"] = 0
    upper = dict(data["rooms"][0], id="up1", name="Bedroom 1", floor=1, kind="bedroom", box=[600, 600, 800, 800])
    upper2 = dict(data["rooms"][1], id="up2", name="Bedroom 2", floor=1, kind="bedroom", box=[600, 805, 800, 1005])
    data["rooms"] += [upper, upper2]
    data["floors"] = ["Ground floor", "First floor"]
    layout = parse_floorplan(data)
    assert min(r.x for r in layout.rooms if r.floor == 1) == 0.0
    assert min(r.z for r in layout.rooms if r.floor == 1) == 0.0


def test_a_single_box_or_no_boxes_leaves_the_models_own_positions():
    data = boxed()
    del data["rooms"][1]["box"]
    layout = parse_floorplan(data)
    assert [(r.x, r.z) for r in layout.rooms] == [(9.0, 9.0), (0.0, 0.0)]
    assert "placed from their outlines" not in layout.notes


def test_prompt_asks_for_boxes():
    assert '"box"' in build_floorplan_prompt() and "0 to 1000" in build_floorplan_prompt()


def test_an_owner_hint_reaches_the_reading_prompt_and_is_kept_short_and_plain():
    from atelier_engine import build_floorplan_prompt

    assert "lounge is 5 m wide" in build_floorplan_prompt("  the lounge\nis   5 m wide ")
    assert "owner of this plan says" not in build_floorplan_prompt("")
    assert len(build_floorplan_prompt("x" * 5000)) < len(build_floorplan_prompt("")) + 500
