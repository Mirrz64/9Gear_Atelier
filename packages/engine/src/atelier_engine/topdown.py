"""Top-down pictures of a furnished room.

`render_topdown` draws the layout exactly: every wall, door, window and piece is where the data says it is.
That drawing is the source of truth. `style_room` then asks an image model to dress it in a chosen style
while keeping the layout (the prompt forbids moving anything). Because the model can still drift, the plain
drawing is always returned alongside the styled picture so the two can be compared.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFont

from .colours import palette_instruction
from .floorplan import Layout, Room
from .furnishing import _rect, _room, _wall_strip, door_spots
from .router import Attempt, ModelRouter
from .styles import build_topdown_prompt, clean_room_type

MAX_SIDE = 1400
WALL = 0.12     # metres
MARGIN = 0.35   # metres of floor-coloured border around the walls

FLOOR = {
    "bedroom": (196, 164, 128), "living": (196, 164, 128), "kitchen": (214, 206, 190),
    "bathroom": (186, 200, 202), "circulation": (205, 190, 170), "storage": (190, 180, 168),
    "garage": (180, 180, 176), "outdoor": (176, 196, 160), "other": (200, 188, 170),
}
COLOURS = {
    "bed": (236, 232, 226), "bedside_table": (140, 104, 76), "wardrobe": (120, 92, 70), "dresser": (146, 110, 80),
    "desk": (160, 124, 90), "chair": (88, 98, 110), "armchair": (150, 160, 170), "sofa": (130, 140, 150),
    "coffee_table": (96, 76, 62), "tv_unit": (70, 56, 48), "dining_table": (150, 112, 80),
    "dining_chair": (96, 84, 76), "bookshelf": (110, 84, 62), "kitchen_counter": (170, 170, 166),
    "rug": (214, 206, 194), "plant": (74, 120, 70), "lamp": (240, 214, 150), "other": (160, 160, 160),
}
HAS_BACK = {"bed", "sofa", "armchair", "chair", "dining_chair", "desk"}
_BACK_SIDE = {0: "n", 90: "e", 180: "s", 270: "w"}  # the side opposite the way the front faces


@dataclass
class StyledRoom:
    sketch: Image.Image
    image: Image.Image
    prompt: str
    provider: str
    seconds: float
    attempts: list[Attempt] = field(default_factory=list)


def _scale(room: Room, px_per_m: float | None) -> float:
    fit = MAX_SIDE / (max(room.w, room.d) + 2 * (WALL + MARGIN))
    return min(px_per_m or 120.0, fit)


def _font(size: int):
    for name in ("DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def render_topdown(layout: Layout, room_id: str, px_per_m: float | None = None, labels: bool = True) -> Image.Image:
    room = _room(layout, room_id)
    k = _scale(room, px_per_m)
    off = WALL + MARGIN
    img = Image.new("RGB", (round((room.w + 2 * off) * k), round((room.d + 2 * off) * k)), (58, 54, 52))
    draw = ImageDraw.Draw(img)

    def px(r) -> tuple[float, float, float, float]:
        return ((r[0] + off) * k, (r[1] + off) * k, (r[2] + off) * k, (r[3] + off) * k)

    # floor, then walls as a band around it
    draw.rectangle(px((0, 0, room.w, room.d)), fill=FLOOR.get(room.kind, FLOOR["other"]))
    draw.rectangle(px((-WALL, -WALL, room.w + WALL, room.d + WALL)), outline=(30, 28, 28), width=max(2, round(WALL * k)))

    # doors: a gap in the wall with the open door leaf drawn as a thin line; windows: a pale strip in the wall
    def wall_band(wall: str, lo: float, hi: float) -> tuple[float, float, float, float]:
        return {"n": (lo, -WALL, hi, 0), "s": (lo, room.d, hi, room.d + WALL),
                "w": (-WALL, lo, 0, hi), "e": (room.w, lo, room.w + WALL, hi)}[wall]

    for wall, offset, width in door_spots(layout, room):
        lo, hi = offset - width / 2, offset + width / 2
        draw.rectangle(px(wall_band(wall, lo, hi)), fill=FLOOR.get(room.kind, FLOOR["other"]))
        leaf = {"n": (lo, 0, lo, width), "s": (lo, room.d - width, lo, room.d),
                "w": (0, lo, width, lo), "e": (room.w - width, lo, room.w, lo)}[wall]
        draw.line((px((leaf[0], leaf[1], 0, 0))[0], px((leaf[0], leaf[1], 0, 0))[1],
                   px((leaf[2], leaf[3], 0, 0))[0], px((leaf[2], leaf[3], 0, 0))[1]), fill=(110, 84, 60), width=2)
    for w in layout.windows:
        if w.room == room_id:
            draw.rectangle(px(wall_band(w.wall, w.offset - w.width / 2, w.offset + w.width / 2)), fill=(150, 196, 236))

    pieces = [f for f in layout.furniture if f.room == room_id]
    for p in sorted(pieces, key=lambda f: f.type != "rug"):  # rugs go underneath
        r = _rect(p)
        box = px(r)
        colour = COLOURS.get(p.type, COLOURS["other"])
        draw.rounded_rectangle(box, radius=max(2, round(0.05 * k)), fill=colour, outline=(40, 36, 34), width=1)
        if p.type in HAS_BACK:
            t = min(0.16, p.w / 3, p.d / 3)
            side = _BACK_SIDE.get(p.rotation, "n")
            back = {"n": (r[0], r[1], r[2], r[1] + t), "s": (r[0], r[3] - t, r[2], r[3]),
                    "w": (r[0], r[1], r[0] + t, r[3]), "e": (r[2] - t, r[1], r[2], r[3])}[side]
            draw.rectangle(px(back), fill=tuple(max(0, c - 40) for c in colour))
        if labels and p.type not in ("lamp", "rug"):
            text = (p.name or p.type).replace("_", " ")
            size = max(10, round(0.14 * k))
            font = _font(size)
            while size > 8 and font.getlength(text) > (box[2] - box[0]) - 4:  # shrink until it fits the piece
                size -= 1
                font = _font(size)
            if font.getlength(text) <= (box[2] - box[0]) - 4:
                draw.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text, font=font, fill=(20, 20, 20), anchor="mm")
    return img


def style_room(
    layout: Layout, room_id: str, mode: str, style: str, router: ModelRouter,
    palette: str | None = "auto", colours: str | list[str] | None = None,
    reference: Image.Image | None = None,
) -> StyledRoom:
    """The drawn layout, dressed in a style by the image model. Layout is kept by instruction, not guaranteed."""
    room = _room(layout, room_id)
    colour_line, _ = palette_instruction(palette, colours)
    room_type = clean_room_type(room.kind if room.kind != "other" else room.name.lower())
    sketch = render_topdown(layout, room_id)
    prompt = build_topdown_prompt(mode, style, room_type, colour_line)
    if reference is not None:
        prompt += (
            " The first image is the floor layout and decides where everything goes. The second image is the "
            "approved design of this same room: use its furniture types, shapes, materials, colours, flooring and "
            "soft furnishings so the top view shows the same room. Do not copy its camera angle."
        )
    result = router.edit(sketch, prompt) if reference is None else router.edit(sketch, prompt, reference)
    return StyledRoom(sketch=sketch, image=result.image, prompt=prompt, provider=result.provider,
                      seconds=result.seconds, attempts=result.attempts)
