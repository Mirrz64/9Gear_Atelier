import shutil
import subprocess

import pytest
from PIL import Image

from atelier_engine import TOUR_MAX_STOPS, TourError, TourStop, clean_layout, render_tour
from atelier_engine.tour import BRASS, HEIGHT, PLAN_W, VISITED_FILL, WIDTH, _background, _label

LAYOUT = clean_layout({
    "floors": ["Ground floor"],
    "rooms": [
        {"id": "living", "name": "Living room", "floor": 0, "kind": "living", "x": 0, "z": 0, "w": 6, "d": 4},
        {"id": "bed", "name": "Bedroom", "floor": 0, "kind": "bedroom", "x": 6, "z": 0, "w": 4, "d": 4},
        {"id": "bath", "name": "Bathroom", "floor": 0, "kind": "bathroom", "x": 0, "z": 4, "w": 3, "d": 3},
    ],
    "doors": [],
})
PHOTO = Image.new("RGB", (800, 500), (120, 80, 60))
DESIGN = Image.new("RGB", (800, 500), (60, 100, 120))
def _ffmpeg_path():
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


FFMPEG = _ffmpeg_path()
HAS_FFMPEG = bool(FFMPEG)


def reveal(room_id, name):
    return TourStop(room_id, name, before=PHOTO, after=DESIGN)


def test_a_stop_is_a_walkthrough_when_it_has_a_clip_and_a_reveal_otherwise():
    assert TourStop("a", "A", clip=b"x").kind == "walkthrough"
    assert reveal("a", "A").kind == "reveal"
    assert _label("reveal") == "Before and after"


def test_the_current_room_is_lit_and_visited_rooms_are_tinted():
    stops = [reveal("living", "Living room"), reveal("bed", "Bedroom")]
    frame = _background(LAYOUT, stops, 1, "Tour", "footer")
    assert frame.size == (WIDTH, HEIGHT)
    # plan is scaled to fit the left panel, so sample the middle of each room's box
    pixels = {frame.getpixel((x, y)) for x in range(60, PLAN_W - 60, 12) for y in range(260, 900, 12)}
    assert BRASS in pixels           # the bedroom, where the tour is now
    assert VISITED_FILL in pixels    # the living room, already shown
    assert frame.getpixel((WIDTH - 20, HEIGHT // 2)) != (255, 255, 255)   # dark stage on the right


def test_bad_tours_are_refused():
    with pytest.raises(TourError):
        render_tour(LAYOUT, [], "Tour")
    with pytest.raises(TourError):
        render_tour(LAYOUT, [reveal("living", "L")] * (TOUR_MAX_STOPS + 1), "Tour")


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg is not installed")
def test_a_stop_with_nothing_to_show_is_refused():
    with pytest.raises(TourError, match="Bathroom"):
        render_tour(LAYOUT, [TourStop("bath", "Bathroom")], "Tour")


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg is not installed")
def test_a_tour_of_reveals_and_clips_renders_to_one_mp4(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run(
        [FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=1",
         "-pix_fmt", "yuv420p", str(clip)], check=True,
    )
    stops = [TourStop("living", "Living room", clip=clip.read_bytes()), reveal("bed", "Bedroom")]
    data = render_tour(LAYOUT, stops, "Adeola residence", "Afro contemporary")
    assert data[4:8] == b"ftyp" and len(data) > 10_000
    out = tmp_path / "tour.mp4"
    out.write_bytes(data)
    info = subprocess.run([FFMPEG, "-i", str(out)], capture_output=True, text=True).stderr
    assert "1920x1080" in info
    # 3 s title card + 1 s clip + 5 s reveal
    assert "Duration: 00:00:09" in info
