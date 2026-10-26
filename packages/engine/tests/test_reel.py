import shutil

import pytest
from PIL import Image, ImageDraw

from atelier_engine import extract_palette, render_reel
from atelier_engine.reel import END_CARD, FPS, HEIGHT, HOLD_AFTER, HOLD_BEFORE, WIDTH, WIPE, iter_frames

BEFORE = Image.new("RGB", (800, 600), (200, 30, 30))
AFTER = Image.new("RGB", (800, 600), (30, 30, 200))


def test_reel_has_expected_frames_and_size():
    frames = list(iter_frames(BEFORE, AFTER, "Japandi bedroom", "Sage and cream"))
    expected = sum(round(s * FPS) for s in (HOLD_BEFORE, WIPE, HOLD_AFTER, END_CARD))
    assert len(frames) == expected
    assert all(f.size == (WIDTH, HEIGHT) for f in frames[:3])


def test_design_sweeps_in_from_the_right():
    frames = list(iter_frames(BEFORE, AFTER, "Title"))
    middle = frames[round(HOLD_BEFORE * FPS) + round(WIPE * FPS) // 2]
    y = HEIGHT // 2
    left, right = middle.getpixel((100, y)), middle.getpixel((WIDTH - 100, y))
    assert left[0] > left[2]   # original (red) still on the left
    assert right[2] > right[0]  # design (blue) arriving on the right


def test_first_and_held_frames():
    frames = list(iter_frames(BEFORE, AFTER, "Title"))
    y = HEIGHT // 2
    assert frames[0].getpixel((WIDTH // 2, y))[0] > 150      # all original
    held = frames[round((HOLD_BEFORE + WIPE) * FPS) + 5]
    assert held.getpixel((WIDTH // 2, y))[2] > 150             # all design


def _has_ffmpeg() -> bool:
    try:
        import imageio_ffmpeg  # noqa: F401
        return True
    except ImportError:
        return bool(shutil.which("ffmpeg"))


@pytest.mark.skipif(not _has_ffmpeg(), reason="ffmpeg not available")
def test_render_produces_mp4():
    data = render_reel(BEFORE, AFTER, "Title", "Subtitle")
    assert data[4:8] == b"ftyp" and len(data) > 10_000


def test_fabric_palette_prefers_vivid_colours():
    img = Image.new("RGB", (400, 300), (245, 245, 245))
    d = ImageDraw.Draw(img)
    for i in range(0, 400, 40):
        d.rectangle((i, 40, i + 20, 260), fill=(75, 44, 111))
        d.rectangle((i + 20, 40, i + 40, 260), fill=(200, 165, 90))
    colours = extract_palette(img)
    assert colours[:2] == ["#C8A55A", "#4B2C6F"] or colours[:2] == ["#4B2C6F", "#C8A55A"]
    assert len(colours) <= 3


def test_plain_photo_gives_one_colour():
    assert extract_palette(Image.new("RGB", (100, 100), (30, 91, 69))) == ["#1E5B45"]
