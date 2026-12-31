import pytest
from PIL import Image, ImageChops

from atelier_engine import clean_layout, render_topdown, style_room
from atelier_engine.router import Attempt
from atelier_engine.styles import StyleNotFound, build_topdown_prompt
from atelier_engine.topdown import COLOURS, MAX_SIDE, MARGIN, WALL


def layout(furniture=()):
    return clean_layout({
        "rooms": [{"id": "bed", "name": "Bedroom", "kind": "bedroom", "x": 0, "z": 0, "w": 4.0, "d": 3.0},
                  {"id": "hall", "name": "Hall", "x": 4.0, "z": 0, "w": 2.0, "d": 3.0}],
        "doors": [{"a": "bed", "b": "hall"}],
        "windows": [{"room": "bed", "wall": "n", "offset": 2.0, "width": 1.5}],
        "furniture": [dict(f, room="bed") for f in furniture],
    })


BED = {"type": "bed", "x": 0.0, "z": 0.7, "w": 2.0, "d": 1.6, "rotation": 270}


def pixel(img, k, x, z):
    off = WALL + MARGIN
    return img.getpixel((round((x + off) * k), round((z + off) * k)))


def test_render_is_sized_from_the_room():
    img = render_topdown(layout(), "bed", px_per_m=100)
    assert img.size == (round((4.0 + 2 * (WALL + MARGIN)) * 100), round((3.0 + 2 * (WALL + MARGIN)) * 100))


def test_render_never_exceeds_the_size_limit():
    big = clean_layout({"rooms": [{"id": "hall", "name": "Ballroom", "x": 0, "z": 0, "w": 40, "d": 20}]})
    assert max(render_topdown(big, "hall").size) <= MAX_SIDE + 1


def test_furniture_is_drawn_where_the_data_says():
    img = render_topdown(layout([BED]), "bed", px_per_m=100, labels=False)
    inside = pixel(img, 100, 1.0, 1.5)    # middle of the bed
    outside = pixel(img, 100, 3.0, 2.5)   # open floor
    assert inside == COLOURS["bed"]
    assert outside != COLOURS["bed"]


def test_the_head_of_the_bed_is_marked_on_the_back_side():
    # front faces right (270), so the back/head is on the left
    img = render_topdown(layout([BED]), "bed", px_per_m=100, labels=False)
    head, foot = pixel(img, 100, 0.05, 1.5), pixel(img, 100, 1.95, 1.5)
    assert sum(head) < sum(foot)


def test_doors_and_windows_open_the_wall():
    img = render_topdown(layout(), "bed", px_per_m=100, labels=False)
    off = WALL + MARGIN
    wall_y = round((off - WALL / 2) * 100)
    window = img.getpixel((round((2.0 + off) * 100), wall_y))
    solid = img.getpixel((round((0.4 + off) * 100), wall_y))
    assert window != solid


def test_different_layouts_draw_differently():
    a = render_topdown(layout([BED]), "bed", labels=False)
    b = render_topdown(layout(), "bed", labels=False)
    assert ImageChops.difference(a, b).getbbox() is not None


def test_prompt_names_the_style_and_forbids_moving_things():
    prompt = build_topdown_prompt("interior", "scandinavian", "bedroom", "Use warm neutrals.")
    assert "Scandinavian" in prompt and "bedroom" in prompt and "warm neutrals" in prompt
    assert "do not move" in prompt.lower()
    with pytest.raises(StyleNotFound):
        build_topdown_prompt("interior", "nonsense")


class FakeRouter:
    def __init__(self):
        self.calls = []

    def edit(self, image, prompt):
        self.calls.append((image.size, prompt))

        class Result:
            pass

        r = Result()
        r.image, r.provider, r.seconds, r.attempts = Image.new("RGB", (64, 64), "white"), "fake", 1.2, [Attempt("fake", True, 1.2)]
        return r


def test_style_room_sends_the_drawn_layout_and_returns_both_pictures():
    router = FakeRouter()
    result = style_room(layout([BED]), "bed", "interior", "scandinavian", router)
    assert len(router.calls) == 1
    assert router.calls[0][0] == result.sketch.size
    assert "Scandinavian" in result.prompt and "bedroom" in result.prompt
    assert result.provider == "fake" and result.image.size == (64, 64)


def test_style_room_rejects_unknown_styles_before_calling_the_model():
    router = FakeRouter()
    with pytest.raises(StyleNotFound):
        style_room(layout(), "bed", "interior", "nonsense", router)
    assert router.calls == []
