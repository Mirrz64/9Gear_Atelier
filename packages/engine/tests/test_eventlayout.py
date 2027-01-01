import pytest

from atelier_engine import check_room, clean_layout, plan_event_room


def hall(w=16.0, d=12.0):
    return clean_layout({
        "rooms": [{"id": "hall", "name": "Main hall", "kind": "other", "x": 0, "z": 0, "w": w, "d": d},
                  {"id": "foyer", "name": "Foyer", "x": w, "z": 0, "w": 3.0, "d": 4.0}],
        "doors": [{"a": "hall", "b": "foyer"}, {"a": "hall", "b": "outside"}],
    })


def pieces(plan, kind=None):
    return [f for f in plan.layout.furniture if f.room == "hall" and (kind is None or f.type == kind)]


def test_round_tables_seat_everyone_and_fit_the_hall():
    plan = plan_event_room(hall(), "hall", 60, "rounds", seats=10)
    tables = pieces(plan, "round_table")
    assert len(tables) == 6 and plan.seated == 60 and plan.short_by == 0
    assert len(pieces(plan, "stage")) == 1
    assert check_room(plan.layout, "hall") == []          # nothing overlaps, blocks a door or cuts the floor off


def test_a_hall_that_is_too_small_says_how_many_it_can_seat():
    plan = plan_event_room(hall(9, 8), "hall", 200, "rounds", seats=10, stage=False)
    assert 0 < plan.seated < 200 and plan.short_by == 200 - plan.seated
    assert any("short of 200" in n for n in plan.notes)


def test_theatre_rows_keep_a_central_aisle_and_stop_when_everyone_has_a_seat():
    plan = plan_event_room(hall(), "hall", 120, "theatre", stage=True)
    rows = pieces(plan, "chair_row")
    assert plan.seated == 120 and rows
    middle = 16.0 / 2
    assert not any(r.x < middle < r.x + r.w for r in rows), "no row may cross the centre aisle"
    assert max(r.w for r in rows) <= 6.0
    assert check_room(plan.layout, "hall") == []


def test_church_has_an_altar_pews_and_no_stage():
    plan = plan_event_room(hall(), "hall", 80, "church")
    assert len(pieces(plan, "altar")) == 1 and not pieces(plan, "stage") and pieces(plan, "pew")
    assert plan.seated == 80


def test_other_rooms_keep_their_furniture_and_the_same_room_is_replaced():
    start = clean_layout({**hall().to_dict(), "furniture": [
        {"room": "foyer", "type": "plant", "x": 0.2, "z": 0.2, "w": 0.4, "d": 0.4},
        {"room": "hall", "type": "sofa", "x": 1, "z": 1, "w": 2, "d": 0.9}]})
    plan = plan_event_room(start, "hall", 30, "banquet")
    assert [f.type for f in plan.layout.furniture if f.room == "foyer"] == ["plant"]
    assert not pieces(plan, "sofa") and pieces(plan, "long_table")


def test_bad_arrangement_is_refused_and_absurd_numbers_are_clamped():
    with pytest.raises(ValueError):
        plan_event_room(hall(), "hall", 10, "disco")
    plan = plan_event_room(hall(), "hall", 10**9, "rounds", seats=1000)
    assert plan.guests == 2000 and plan.seated <= plan.guests + 14
