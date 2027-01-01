"""Tour videos: each room's walkthrough (or a before/after reveal where there is no walkthrough),
joined into one landscape video with the floor plan beside it and the current room lit up."""

import os
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass

from PIL import Image, ImageDraw

from .floorplan import Layout, Room
from .reel import BRASS, INK, MUTED, PAPER, ReelError, _ease, _ffmpeg, _font, _pill

WIDTH, HEIGHT, FPS = 1920, 1080, 30
PLAN_W = 640                      # the plan panel on the left; the clip gets the rest
MAX_STOPS = 12
TITLE_SECONDS = 3.0
HOLD_BEFORE, WIPE, HOLD_AFTER = 1.0, 2.0, 2.0   # a reveal stop lasts 5 seconds

ROOM_FILL = (226, 231, 230)
ROOM_OUT = (120, 132, 134)
SKIPPED_FILL = (240, 242, 241)
VISITED_FILL = (214, 196, 150)


class TourError(ReelError):
    """The tour could not be rendered."""


@dataclass
class TourStop:
    room_id: str
    name: str
    clip: bytes | None = None          # an MP4 walkthrough of the room, or
    before: Image.Image | None = None  # the photo and the design, for a before/after reveal
    after: Image.Image | None = None

    @property
    def kind(self) -> str:
        return "walkthrough" if self.clip else "reveal"


def _label(kind: str) -> str:
    return "Walkthrough" if kind == "walkthrough" else "Before and after"


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return (text.rstrip() + "…") if text else ""


def _draw_plan(
    img: Image.Image, layout: Layout, floor: int, current: str | None, in_tour: set[str], visited: set[str]
) -> None:
    """Draw one floor of the plan into the left panel. The current room is brass, rooms already
    shown are tinted, and rooms that are not part of the tour are faded."""
    rooms: list[Room] = [r for r in layout.rooms if r.floor == floor]
    if not rooms:
        return
    draw = ImageDraw.Draw(img)
    left, top, right, bottom = 40, 250, PLAN_W - 40, HEIGHT - 150
    x0, z0 = min(r.x for r in rooms), min(r.z for r in rooms)
    bw, bd = max(r.x + r.w for r in rooms) - x0, max(r.z + r.d for r in rooms) - z0
    scale = min((right - left) / max(bw, 0.1), (bottom - top) / max(bd, 0.1))
    ox = left + ((right - left) - bw * scale) / 2
    oz = top + ((bottom - top) - bd * scale) / 2
    small, bold = _font(20), _font(22, bold=True)
    for room in rooms:
        box = (
            ox + (room.x - x0) * scale, oz + (room.z - z0) * scale,
            ox + (room.x + room.w - x0) * scale, oz + (room.z + room.d - z0) * scale,
        )
        if room.id == current:
            fill, ink = BRASS, PAPER
        elif room.id in visited:
            fill, ink = VISITED_FILL, INK
        elif room.id in in_tour:
            fill, ink = ROOM_FILL, INK
        else:
            fill, ink = SKIPPED_FILL, ROOM_OUT
        draw.rectangle(box, fill=fill, outline=INK if room.id == current else ROOM_OUT, width=4 if room.id == current else 2)
        font = bold if room.id == current else small
        width = int(box[2] - box[0]) - 10
        if width > 36:
            text = _fit_text(draw, room.name, font, width)
            tw = draw.textlength(text, font=font)
            draw.text(((box[0] + box[2]) / 2 - tw / 2, (box[1] + box[3]) / 2 - 12), text, font=font, fill=ink)


def _floor_name(layout: Layout, floor: int) -> str:
    if len(layout.floors) > 1 and 0 <= floor < len(layout.floors):
        return layout.floors[floor]
    return ""


def _background(
    layout: Layout, stops: list[TourStop], index: int | None, title: str, footer: str
) -> Image.Image:
    """The full frame without the clip: plan on the left (paper), dark stage on the right."""
    img = Image.new("RGB", (WIDTH, HEIGHT), INK)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, PLAN_W, HEIGHT), fill=PAPER)
    d.rectangle((PLAN_W - 3, 0, PLAN_W, HEIGHT), fill=BRASS)
    in_tour = {s.room_id for s in stops}
    rooms = {r.id: r for r in layout.rooms}

    if index is None:
        floor = rooms[stops[0].room_id].floor if stops and stops[0].room_id in rooms else 0
        d.text((40, 60), title.upper(), font=_font(24, bold=True), fill=BRASS)
        d.text((40, 110), "The rooms in this tour", font=_font(40, bold=True), fill=INK)
        _draw_plan(img, layout, floor, None, in_tour, set())
    else:
        stop = stops[index]
        room = rooms.get(stop.room_id)
        floor = room.floor if room else 0
        d.text((40, 60), title.upper(), font=_font(24, bold=True), fill=BRASS)
        d.text((40, 110), _fit_text(d, stop.name, _font(52, bold=True), PLAN_W - 80), font=_font(52, bold=True), fill=INK)
        sub = f"Room {index + 1} of {len(stops)}  ·  {_label(stop.kind)}"
        d.text((40, 185), sub, font=_font(26), fill=(95, 108, 110))
        _draw_plan(img, layout, floor, stop.room_id, in_tour, {s.room_id for s in stops[:index]})
        if _floor_name(layout, floor):
            d.text((40, HEIGHT - 190), _floor_name(layout, floor), font=_font(22), fill=(95, 108, 110))
    d.text((40, HEIGHT - 90), footer, font=_font(24), fill=(95, 108, 110))
    return img


def _title_card(layout: Layout, stops: list[TourStop], title: str, subtitle: str, footer: str) -> Image.Image:
    img = _background(layout, stops, None, title, footer)
    d = ImageDraw.Draw(img)
    cx = PLAN_W + (WIDTH - PLAN_W) // 2
    big = _font(84, bold=True)
    text = _fit_text(d, title, big, WIDTH - PLAN_W - 160)
    tw = d.textlength(text, font=big)
    d.text((cx - tw / 2, 330), text, font=big, fill=PAPER)
    d.rectangle((cx - 60, 450, cx + 60, 456), fill=BRASS)
    if subtitle:
        sf = _font(38)
        sub = _fit_text(d, subtitle, sf, WIDTH - PLAN_W - 160)
        d.text((cx - d.textlength(sub, font=sf) / 2, 490), sub, font=sf, fill=MUTED)
    y = 590
    for n, stop in enumerate(stops[:MAX_STOPS], 1):
        line = _fit_text(d, f"{n}.  {stop.name}", _font(34), 700)
        d.text((cx - 350, y), line, font=_font(34), fill=MUTED)
        y += 48
    return img


def _reveal_frames(bg: Image.Image, before: Image.Image, after: Image.Image) -> Iterator[Image.Image]:
    """A landscape wipe from the photo to the design, inside the stage area of `bg`."""
    area_w, area_h = WIDTH - PLAN_W - 80, HEIGHT - 160
    b = before.convert("RGB")
    scale = min(area_w / b.width, area_h / b.height)
    size = (max(2, round(b.width * scale)), max(2, round(b.height * scale)))
    b = b.resize(size, Image.LANCZOS)
    a = after.convert("RGB").resize(size, Image.LANCZOS)
    px = PLAN_W + (WIDTH - PLAN_W - size[0]) // 2
    py = (HEIGHT - size[1]) // 2
    tag = _font(30, bold=True)

    def frame(split: float) -> Image.Image:
        img = bg.copy()
        cut = round(size[0] * (1 - split))
        panel = b.copy()
        if cut < size[0]:
            panel.paste(a.crop((cut, 0, size[0], size[1])), (cut, 0))
        img.paste(panel, (px, py))
        draw = ImageDraw.Draw(img)
        if 0 < split < 1:
            draw.rectangle((px + cut - 3, py, px + cut + 3, py + size[1]), fill=BRASS)
        if split < 0.9:
            _pill(draw, (px + 24, py + 24), "Before", tag, INK, PAPER)
        if split > 0.1:
            _pill(draw, (px + size[0] - 170, py + 24), "After", tag, BRASS, INK)
        return img

    for _ in range(round(HOLD_BEFORE * FPS)):
        yield frame(0.0)
    n = round(WIPE * FPS)
    for i in range(1, n + 1):
        yield frame(_ease(i / n))
    for _ in range(round(HOLD_AFTER * FPS)):
        yield frame(1.0)


_ENCODE = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "23", "-an", "-movflags", "+faststart"]


def _run(cmd: list[str], cwd: str, stdin_frames: Iterator[Image.Image] | None = None) -> None:
    try:
        proc = subprocess.Popen(
            cmd, cwd=cwd, stdin=subprocess.PIPE if stdin_frames is not None else None, stderr=subprocess.PIPE
        )
        if stdin_frames is not None:
            assert proc.stdin is not None
            try:
                for frame in stdin_frames:
                    proc.stdin.write(frame.tobytes())
            except BrokenPipeError:
                pass
            finally:
                try:
                    proc.stdin.close()
                except BrokenPipeError:
                    pass
        err = proc.stderr.read().decode(errors="replace") if proc.stderr else ""
        if proc.wait() != 0:
            raise TourError(f"ffmpeg failed: {err.strip()[-300:]}")
    except OSError as exc:
        raise TourError(f"Could not run ffmpeg: {exc}") from exc


def render_tour(
    layout: Layout,
    stops: list[TourStop],
    title: str,
    subtitle: str = "",
    footer: str = "Made with 9Gear Atelier",
) -> bytes:
    """Render the tour to MP4 bytes (H.264, 1920x1080, silent)."""
    if not stops:
        raise TourError("There are no rooms to put in the tour.")
    if len(stops) > MAX_STOPS:
        raise TourError(f"A tour can hold {MAX_STOPS} rooms.")
    ffmpeg = _ffmpeg()
    with tempfile.TemporaryDirectory() as tmp:
        names: list[str] = []

        title_png = os.path.join(tmp, "title.png")
        _title_card(layout, stops, title, subtitle, footer).save(title_png)
        _run(
            [ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", str(TITLE_SECONDS),
             "-i", "title.png", *_ENCODE, "seg-title.mp4"], tmp,
        )
        names.append("seg-title.mp4")

        for i, stop in enumerate(stops):
            bg = _background(layout, stops, i, title, footer)
            seg = f"seg-{i}.mp4"
            if stop.clip:
                bg.save(os.path.join(tmp, f"bg-{i}.png"))
                with open(os.path.join(tmp, f"clip-{i}.mp4"), "wb") as f:
                    f.write(stop.clip)
                stage = WIDTH - PLAN_W
                _run(
                    [ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-i", f"bg-{i}.png",
                     "-i", f"clip-{i}.mp4", "-filter_complex",
                     f"[1:v]fps={FPS},scale={stage - 80}:{HEIGHT - 120}:force_original_aspect_ratio=decrease:"
                     f"force_divisible_by=2,setsar=1[v];[0:v][v]overlay=x={PLAN_W}+({stage}-w)/2:y=(H-h)/2:shortest=1,"
                     f"format=yuv420p[out]", "-map", "[out]", *_ENCODE, seg], tmp,
                )
            elif stop.before is not None and stop.after is not None:
                _run(
                    [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                     "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-", *_ENCODE, seg], tmp,
                    stdin_frames=_reveal_frames(bg, stop.before, stop.after),
                )
            else:
                raise TourError(f"{stop.name} has no video or pictures to show.")
            names.append(seg)

        with open(os.path.join(tmp, "list.txt"), "w", encoding="utf-8") as f:
            f.write("".join(f"file '{n}'\n" for n in names))
        _run(
            [ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt",
             "-c", "copy", "-movflags", "+faststart", "tour.mp4"], tmp,
        )
        with open(os.path.join(tmp, "tour.mp4"), "rb") as f:
            return f.read()
