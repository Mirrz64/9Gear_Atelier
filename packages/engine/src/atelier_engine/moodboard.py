"""A one-page mood board (PDF) for a design: the picture, its colours and its key pieces.

Drawn locally with Pillow, so it costs nothing to make and works without any model."""

from __future__ import annotations

import io
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps

PAGE = (1754, 1240)      # A4 landscape at 150 dpi
MARGIN = 70
MAX_ITEMS = 14
MAX_COLOURS = 6
_HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    names = ["DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"] if bold else ["DejaVuSans.ttf", "arial.ttf", "Arial.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _colour(value: str, fallback: str) -> str:
    return value if isinstance(value, str) and _HEX.fullmatch(value or "") else fallback


def palette_from_text(text: str, name_for=None) -> list[tuple[str, str]]:
    """(name, hex) for each colour code found in a palette description such as 'Calm: #1F2A44, #C8A55A'."""
    seen: list[tuple[str, str]] = []
    for code in _HEX.findall(text or ""):
        code = code.upper()
        if all(code != h for _, h in seen):
            seen.append(((name_for(code) if name_for else code), code))
    return seen[:MAX_COLOURS]


def _fit(text: str, font: ImageFont.ImageFont, width: int, draw: ImageDraw.ImageDraw) -> str:
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def render_moodboard(
    picture: Image.Image,
    title: str,
    subtitle: str = "",
    colours: list[tuple[str, str]] | None = None,
    items: list[str] | None = None,
    studio: str = "",
    brand: str = "#8A6F4E",
    logo: Image.Image | None = None,
    footer: str = "",
) -> bytes:
    """Return the board as PDF bytes."""
    brand = _colour(brand, "#8A6F4E")
    page = Image.new("RGB", PAGE, "#FAF7F2")
    draw = ImageDraw.Draw(page)
    draw.rectangle((0, 0, PAGE[0], 22), fill=brand)

    # the design picture, filling the left side
    box = (MARGIN, MARGIN + 20, 1040, PAGE[1] - MARGIN - 50)
    photo = ImageOps.fit(picture.convert("RGB"), (box[2] - box[0], box[3] - box[1]), Image.Resampling.LANCZOS)
    page.paste(photo, (box[0], box[1]))

    x = 1110
    width = PAGE[0] - MARGIN - x
    y = MARGIN + 20
    draw.text((x, y), _fit(title, _font(54, True), width, draw), font=_font(54, True), fill="#1C1A19")
    y += 78
    if subtitle:
        draw.text((x, y), _fit(subtitle, _font(28), width, draw), font=_font(28), fill="#6B645C")
        y += 56
    y += 20

    colours = (colours or [])[:MAX_COLOURS]
    if colours:
        draw.text((x, y), "COLOURS", font=_font(22, True), fill=brand)
        y += 44
        chip = 86
        per_row = max(1, width // (chip + 30))
        for i, (name, code) in enumerate(colours):
            cx = x + (i % per_row) * (chip + 30)
            cy = y + (i // per_row) * (chip + 70)
            draw.rounded_rectangle((cx, cy, cx + chip, cy + chip), radius=14, fill=code, outline="#D8D0C6", width=2)
            label = _fit(name, _font(17), chip + 24, draw)
            draw.text((cx, cy + chip + 8), label, font=_font(17), fill="#3A3532")
            draw.text((cx, cy + chip + 30), code, font=_font(15), fill="#8A8178")
        y += ((len(colours) - 1) // per_row + 1) * (chip + 70) + 14

    listed = [i for i in (items or []) if i][:MAX_ITEMS]
    if listed:
        draw.text((x, y), "KEY PIECES", font=_font(22, True), fill=brand)
        y += 44
        limit = PAGE[1] - MARGIN - 60
        for entry in listed:
            if y > limit:
                break
            draw.ellipse((x, y + 11, x + 9, y + 20), fill=brand)
            draw.text((x + 26, y), _fit(entry, _font(24), width - 26, draw), font=_font(24), fill="#1C1A19")
            y += 40

    left = MARGIN
    if logo is not None:
        mark = ImageOps.contain(logo.convert("RGBA"), (170, 56), Image.Resampling.LANCZOS)
        page.paste(mark, (left, PAGE[1] - MARGIN - 34 - (mark.height - 28) // 2), mark)
        left += mark.width + 20
    if studio:
        draw.text((left, PAGE[1] - MARGIN - 20), studio, font=_font(26, True), fill=brand)
    if footer:
        draw.text((left, PAGE[1] - MARGIN + 14), _fit(footer, _font(16), 900, draw), font=_font(16), fill="#6B645C")
    note = "Visuals created with 9Gear Atelier"
    draw.text((PAGE[0] - MARGIN - draw.textlength(note, font=_font(18)), PAGE[1] - MARGIN - 14), note, font=_font(18), fill="#8A8178")

    out = io.BytesIO()
    page.save(out, format="PDF", resolution=150.0)
    return out.getvalue()
