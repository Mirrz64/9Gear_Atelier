import json

import pytest

from PIL import Image

from atelier_engine import FloorplanError, clean_layout, check_room, furnish_from_design, furnish_room
from atelier_engine.furnishing import build_furnish_prompt, door_spots, room_sketch


class FakeAnalyst:
    name = "fake"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts = []
        self.sizes = []

    def describe(self, image, prompt):
        self.prompts.append(prompt)
        self.sizes.append(image.size)
        return self.replies.pop(0)


def layout(furniture=(), windows=(), doors=None):
    """A 4 x 3 m bedroom with a hall to its right and a door between them."""
    return clean_layout({
        "rooms": [
            {"id": "bed", "name": "Bedroom", "kind": "bedroom", "x": 0, "z": 0, "w": 4.0, "d": 3.0},
            {"id": "hall", "name": "Hall", "x": 4.0, "z": 0, "w": 2.0, "d": 3.0},
        ],
        "doors": doors if doors is not None else [{"a": "bed", "b": "hall"}],
        "windows": list(windows),
        "furniture": [dict(f, room="bed") for f in furniture],
    })


def kinds(lay):
    return {i.kind for i in check_room(lay, "bed")}


GOOD = [
    {"type": "bed", "x": 0.0, "z": 0.7, "w": 2.0, "d": 1.6, "rotation": 270},
    {"type": "wardrobe", "x": 2.3, "z": 0.0, "w": 1.5, "d": 0.6, "rotation": 0},
    {"type": "bedside_table", "x": 0.0, "z": 0.1, "w": 0.4, "d": 0.4},
]


def test_a_sensible_room_has_no_issues():
    assert check_room(layout(GOOD), "bed") == []


def test_overlapping_furniture_is_flagged_but_lamps_and_rugs_are_not():
    lay = layout(GOOD + [{"type": "wardrobe", "x": 2.6, "z": 0.2, "w": 1.5, "d": 0.6}])
    assert "overlap" in kinds(lay)
    ok = layout(GOOD + [{"type": "lamp", "x": 0.1, "z": 0.15, "w": 0.2, "d": 0.2},
                        {"type": "rug", "x": 0.5, "z": 0.3, "w": 1.5, "d": 2.0}])
    assert check_room(ok, "bed") == []


def test_door_swing_must_stay_clear():
    # the door to the hall is in the middle of the right wall (x = 4, z = 1.5)
    lay = layout(GOOD + [{"type": "armchair", "x": 3.2, "z": 1.1, "w": 0.7, "d": 0.8}])
    assert "door" in kinds(lay)


def test_door_position_set_by_the_user_is_respected():
    lay = layout(GOOD, doors=[{"a": "bed", "b": "hall", "wall": "e", "offset": 2.4}])
    assert door_spots(lay, lay.rooms[0])[0][:2] == ("e", 2.4)
    # the same chair that blocked the middle door is now fine
    lay = layout(GOOD + [{"type": "armchair", "x": 3.2, "z": 1.1, "w": 0.7, "d": 0.8}],
                 doors=[{"a": "bed", "b": "hall", "wall": "e", "offset": 2.4}])
    assert "door" not in kinds(lay)


def test_door_seen_from_the_other_room():
    lay = layout()
    hall = lay.rooms[1]
    assert door_spots(lay, hall)[0] == ("w", 1.5, 0.85)


def test_tall_furniture_cannot_cover_a_window():
    window = {"room": "bed", "wall": "n", "offset": 3.0, "width": 1.2}  # the wardrobe stands against this wall
    assert "window" in kinds(layout(GOOD, windows=[window]))
    assert "window" not in kinds(layout(GOOD, windows=[dict(window, offset=1.0)]))


def test_furniture_that_cuts_the_room_in_two_blocks_the_walkway():
    wall_of_wardrobes = [{"type": "wardrobe", "x": 2.0 + i * 0.0, "z": 0.0, "w": 0.6, "d": 3.0} for i in range(1)]
    lay = layout(wall_of_wardrobes, doors=[{"a": "bed", "b": "hall"}, {"a": "bed", "b": "outside"}])
    assert "walkway" in kinds(lay)


def test_bed_needs_room_to_get_in():
    boxed = [{"type": "bed", "x": 0.0, "z": 0.0, "w": 2.0, "d": 3.0},
             {"type": "wardrobe", "x": 2.2, "z": 0.0, "w": 0.6, "d": 3.0}]
    assert "bed_access" in kinds(layout(boxed))


def test_prompt_carries_the_room_and_the_problems():
    lay = layout()
    issues = check_room(layout([{"type": "wardrobe", "x": 3.0, "z": 1.0, "w": 1.0, "d": 1.0}]), "bed")
    prompt = build_furnish_prompt(lay, "bed", "Modern Viking", issues)
    assert "4.00 m wide" in prompt and "3.00 m deep" in prompt and "Modern Viking" in prompt
    assert "blocks the door" in prompt


def test_sketch_is_a_picture_of_the_room():
    img = room_sketch(layout(GOOD), "bed")
    assert img.size == (400 + 100, 300 + 100)


def test_furnish_room_accepts_a_good_first_answer():
    analyst = FakeAnalyst(json.dumps({"furniture": GOOD}))
    result = furnish_room(layout(), "bed", "Scandinavian", analyst)
    assert result.issues == [] and result.attempts == 1
    assert len(result.layout.furniture) == 3 and len(analyst.prompts) == 1


def test_furnish_room_sends_problems_back_and_uses_the_fix():
    bad = GOOD + [{"type": "wardrobe", "x": 2.6, "z": 0.2, "w": 1.5, "d": 0.6}]  # overlaps the first wardrobe
    analyst = FakeAnalyst("```json\n" + json.dumps({"furniture": bad}) + "\n```", json.dumps({"furniture": GOOD}))
    result = furnish_room(layout(), "bed", "Modern", analyst)
    assert result.issues == [] and result.attempts == 2
    assert "overlaps" in analyst.prompts[1]


def test_furnish_room_returns_the_best_attempt_when_nothing_is_perfect():
    bad = GOOD + [{"type": "wardrobe", "x": 2.6, "z": 0.2, "w": 1.5, "d": 0.6}]
    analyst = FakeAnalyst(*[json.dumps({"furniture": bad})] * 3)
    result = furnish_room(layout(), "bed", "Modern", analyst)
    assert result.issues and len(analyst.prompts) == 3


def test_furnish_room_keeps_furniture_in_other_rooms():
    base = layout().to_dict()
    base["furniture"] = [{"room": "hall", "type": "plant", "x": 0.5, "z": 0.5, "w": 0.4, "d": 0.4}]
    analyst = FakeAnalyst(json.dumps({"furniture": GOOD}))
    result = furnish_room(clean_layout(base), "bed", "Modern", analyst)
    assert {f.room for f in result.layout.furniture} == {"bed", "hall"}


def test_unreadable_answers_raise_and_unknown_rooms_are_rejected():
    with pytest.raises(FloorplanError):
        furnish_room(layout(), "bed", "Modern", FakeAnalyst("nope", "nope", "nope"))
    with pytest.raises(FloorplanError):
        furnish_room(layout(), "ghost", "Modern", FakeAnalyst())


# ---------- bed placement (the floating bed, tables at the foot, wardrobe beside the bed) ----------

from atelier_engine.furnishing import tidy_room  # noqa: E402


def room_of(lay):
    return [f for f in lay.furniture if f.room == "bed"]


def test_bed_head_must_touch_a_wall():
    floating = [{"type": "bed", "x": 1.0, "z": 0.6, "w": 1.6, "d": 2.0, "rotation": 0}]
    assert "bed_head" in kinds(layout(floating))


def test_bedside_table_at_the_foot_is_flagged():
    foot = [{"type": "bed", "x": 1.2, "z": 0.0, "w": 1.6, "d": 2.0, "rotation": 0},
            {"type": "bedside_table", "x": 0.7, "z": 2.5, "w": 0.4, "d": 0.4}]
    assert "bedside" in kinds(layout(foot))


def test_wardrobe_squeezing_one_side_of_the_bed_is_flagged():
    squeezed = [{"type": "bed", "x": 1.2, "z": 0.0, "w": 1.6, "d": 2.0, "rotation": 0},
                {"type": "wardrobe", "x": 2.9, "z": 0.0, "w": 0.6, "d": 1.5, "rotation": 90}]
    assert "bed_access" in kinds(layout(squeezed))


def test_tidy_slides_the_bed_to_its_wall_and_puts_tables_beside_the_head():
    lay = layout([{"type": "bed", "x": 1.2, "z": 0.6, "w": 1.6, "d": 2.0, "rotation": 0},
                  {"type": "bedside_table", "x": 0.7, "z": 2.5, "w": 0.4, "d": 0.4},
                  {"type": "bedside_table", "x": 2.9, "z": 2.5, "w": 0.4, "d": 0.4}])
    fixed = tidy_room(lay, "bed")
    bed = next(f for f in room_of(fixed) if f.type == "bed")
    assert bed.z == 0.0 and bed.rotation == 0
    tables = [f for f in room_of(fixed) if f.type == "bedside_table"]
    assert all(t.z == 0.0 for t in tables)
    assert sorted(round(t.x, 2) for t in tables) == [0.78, 2.82]
    assert check_room(fixed, "bed") == []


def test_tidy_turns_a_bed_to_the_nearest_wall_when_its_own_head_is_far_away():
    lay = layout([{"type": "bed", "x": 1.9, "z": 0.7, "w": 2.0, "d": 1.6, "rotation": 270}])
    bed = next(f for f in tidy_room(lay, "bed").furniture if f.type == "bed")
    assert bed.rotation == 90 and bed.x == 2.0 and (bed.w, bed.d) == (2.0, 1.6)


def test_tidy_leaves_other_rooms_and_bedless_rooms_alone():
    lay = layout([{"type": "wardrobe", "x": 2.9, "z": 0.0, "w": 0.6, "d": 1.0}])
    assert tidy_room(lay, "bed") is lay


def test_prompt_explains_where_beds_and_bedside_tables_go():
    prompt = build_furnish_prompt(layout(), "bed", "Modern")
    assert "BOTH long sides" in prompt and "Never put them at the foot" in prompt


def test_furnish_from_design_sends_the_design_picture_and_replaces_the_rooms_furniture():
    start = layout(furniture=[{"type": "sofa", "x": 0.2, "z": 2.0, "w": 2.0, "d": 0.8}])
    analyst = FakeAnalyst(json.dumps({"furniture": GOOD}))
    picture = Image.new("RGB", (640, 480), "white")
    result = furnish_from_design(start, "bed", picture, analyst)
    assert analyst.sizes == [(640, 480)]                       # the design picture, not the drawing
    assert "finished design" in analyst.prompts[0] and "estimates" in analyst.prompts[0]
    assert result.issues == [] and len(result.layout.furniture) == 3
    assert not any(f.type == "sofa" for f in result.layout.furniture)


def test_furnish_from_design_repairs_like_a_normal_suggestion():
    bad = GOOD + [{"type": "wardrobe", "x": 2.6, "z": 0.2, "w": 1.5, "d": 0.6}]
    analyst = FakeAnalyst(json.dumps({"furniture": bad}), json.dumps({"furniture": GOOD}))
    result = furnish_from_design(layout(), "bed", Image.new("RGB", (64, 64)), analyst)
    assert result.attempts == 2 and result.issues == []
    assert "overlaps" in analyst.prompts[1] and "finished design" in analyst.prompts[1]


def test_door_openings_report_the_index_of_each_door_from_both_sides():
    from atelier_engine.furnishing import door_openings

    lay = layout(doors=[{"a": "hall", "b": "outside"}, {"a": "bed", "b": "hall"}])
    bed = next(r for r in lay.rooms if r.id == "bed")
    hall = next(r for r in lay.rooms if r.id == "hall")
    assert [i for i, *_ in door_openings(lay, bed)] == [1]
    assert sorted(i for i, *_ in door_openings(lay, hall)) == [0, 1]
