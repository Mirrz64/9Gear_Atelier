"""Before/after reveal reels: a vertical video for Instagram, TikTok and WhatsApp status."""

import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, FPS = 1080, 1920, 30
INK = (30, 42, 47)
PAPER = (250, 251, 249)
BRASS = (165, 127, 53)
MUTED = (185, 195, 196)

# seconds for each part of the reel
HOLD_BEFORE, WIPE, HOLD_AFTER, END_CARD = 1.2, 2.0, 2.2, 1.6


class ReelError(RuntimeError):
    """The reel could not be rendered."""


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    names = (
        ["DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"] if bold else ["DejaVuSans.ttf", "arial.ttf", "Arial.ttf"]
    )
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _fit(image: Image.Image, width: int, max_height: int) -> Image.Image:
    """Fill the panel width; crop the height if the photo is very tall."""
    img = image.convert("RGB")
    height = round(width * img.height / img.width)
    img = img.resize((width, height), Image.LANCZOS)
    if height > max_height:
        top = (height - max_height) // 2
        img = img.crop((0, top, width, top + max_height))
    return img


def _ease(t: float) -> float:
    return t * t * (3 - 2 * t)  # smoothstep: slow start, slow finish


def _pill(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font, fill, colour) -> None:
    x, y = xy
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    w, h = right - left, bottom - top
    draw.rounded_rectangle((x, y, x + w + 44, y + h + 28), radius=(h + 28) // 2, fill=fill)
    draw.text((x + 22, y + 14 - top), text, font=font, fill=colour)


def _centred(draw, y: int, text: str, font, colour) -> int:
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text(((WIDTH - (right - left)) // 2, y - top), text, font=font, fill=colour)
    return y + (bottom - top)


def iter_frames(
    before: Image.Image, after: Image.Image, title: str, subtitle: str = "", watermark: bool = True
) -> Iterator[Image.Image]:
    panel_w = WIDTH  # edge to edge, so the room fills as much of the phone as possible
    b = _fit(before, panel_w, 1240)
    a = _fit(after.resize(before.size, Image.LANCZOS) if after.size != before.size else after, panel_w, 1240)
    panel_h = b.height
    px, py = 0, (HEIGHT - panel_h) // 2 - 40

    base = Image.new("RGB", (WIDTH, HEIGHT), INK)
    d = ImageDraw.Draw(base)
    _centred(d, 150, "9Gear Atelier", _font(52, bold=True), PAPER)
    y = _centred(d, py + panel_h + 70, title, _font(46, bold=True), PAPER)
    if subtitle:
        _centred(d, y + 26, subtitle, _font(34), MUTED)
    if watermark:
        _centred(d, HEIGHT - 120, "Made with 9Gear Atelier", _font(30), MUTED)

    tag_font = _font(34, bold=True)

    def frame(split: float) -> Image.Image:
        """split = how much of the design has been revealed, 0 to 1. It sweeps in from the right,
        so the original stays on the left under "Before" and the design on the right under "After"."""
        img = base.copy()
        cut = round(panel_w * (1 - split))
        panel = b.copy()
        if cut < panel_w:
            panel.paste(a.crop((cut, 0, panel_w, panel_h)), (cut, 0))
        img.paste(panel, (px, py))
        draw = ImageDraw.Draw(img)
        if 0 < split < 1:
            draw.rectangle((px + cut - 3, py, px + cut + 3, py + panel_h), fill=BRASS)
        if split < 0.9:
            _pill(draw, (px + 32, py + 32), "Before", tag_font, INK, PAPER)
        if split > 0.1:
            _pill(draw, (px + panel_w - 190, py + 32), "After", tag_font, BRASS, INK)
        return img

    for _ in range(round(HOLD_BEFORE * FPS)):
        yield frame(0.0)
    wipe_frames = round(WIPE * FPS)
    for i in range(1, wipe_frames + 1):
        yield frame(_ease(i / wipe_frames))
    for _ in range(round(HOLD_AFTER * FPS)):
        yield frame(1.0)

    end = Image.new("RGB", (WIDTH, HEIGHT), INK)
    d = ImageDraw.Draw(end)
    y = _centred(d, 760, "9Gear Atelier", _font(84, bold=True), PAPER)
    d.rectangle((WIDTH // 2 - 60, y + 50, WIDTH // 2 + 60, y + 56), fill=BRASS)
    y = _centred(d, y + 110, title, _font(44), PAPER)
    _centred(d, y + 40, "Design any room or venue from a photo", _font(34), MUTED)
    for _ in range(round(END_CARD * FPS)):
        yield end


def _ffmpeg() -> str:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        path = shutil.which("ffmpeg")
        if path:
            return path
    raise ReelError("ffmpeg is not available. Run: pip install imageio-ffmpeg")


def render_reel(
    before: Image.Image, after: Image.Image, title: str, subtitle: str = "", watermark: bool = True
) -> bytes:
    """Render the reel to MP4 bytes (H.264, plays on phones and social apps)."""
    fd, out_path = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    cmd = [
        _ffmpeg(), "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "22",
        "-movflags", "+faststart", out_path,
    ]
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        try:
            for frame in iter_frames(before, after, title, subtitle, watermark):
                proc.stdin.write(frame.tobytes())
        finally:
            proc.stdin.close()
        err = proc.stderr.read().decode(errors="replace") if proc.stderr else ""
        if proc.wait() != 0:
            raise ReelError(f"ffmpeg failed: {err.strip()[:300]}")
        with open(out_path, "rb") as f:
            return f.read()
    except OSError as exc:
        raise ReelError(f"Could not run ffmpeg: {exc}") from exc
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)
