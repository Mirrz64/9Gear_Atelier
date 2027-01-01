"""Colour palettes: auto, preset or the user's own colours, turned into a prompt line."""

import re
from dataclasses import dataclass

AUTO = "auto"
CUSTOM = "custom"
MAX_CUSTOM_COLOURS = 3
_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


class InvalidPalette(ValueError):
    """Unknown preset or badly formed custom colours."""


@dataclass(frozen=True)
class Palette:
    key: str
    name: str
    colours: tuple[tuple[str, str], ...]  # (colour name, hex)


PRESETS: dict[str, Palette] = {
    p.key: p
    for p in [
        Palette("warm_neutrals", "Warm neutrals", (("warm white", "#F4EFE6"), ("oatmeal", "#D8C9B0"), ("walnut brown", "#6B4A33"))),
        Palette("sage_cream", "Sage and cream", (("sage green", "#9CAF88"), ("cream", "#F3EEDC"), ("light oak", "#B08D57"))),
        Palette("navy_gold", "Navy and gold", (("navy", "#1F2A44"), ("gold", "#C8A55A"), ("ivory", "#F5F2EA"))),
        Palette("blush_gold", "Blush and gold", (("blush pink", "#E8C4C0"), ("gold", "#C8A55A"), ("soft white", "#FAF6F0"))),
        Palette("emerald_brass", "Emerald and brass", (("emerald green", "#1E5B45"), ("brass", "#B08A3E"), ("stone", "#EDE6D8"))),
        Palette("royal_purple_gold", "Royal purple and gold", (("royal purple", "#4B2C6F"), ("gold", "#C8A55A"), ("pale lilac", "#F4F0F7"))),
        Palette("terracotta_olive", "Terracotta and olive", (("terracotta", "#B5583A"), ("olive green", "#6E7F5A"), ("sand", "#EADFCF"))),
        Palette("coastal_blue", "Coastal blues", (("denim blue", "#3E6A8A"), ("pale sky blue", "#BFD6E2"), ("shell white", "#F6F3EC"))),
        Palette("coral_teal", "Coral and teal", (("coral", "#E5735C"), ("teal", "#1F7A7A"), ("warm white", "#F6EFE7"))),
        Palette("plum_mustard", "Plum and mustard", (("plum", "#5B2A4A"), ("mustard", "#C99A2E"), ("linen", "#EDE4D8"))),
        Palette("black_white", "Black and white", (("black", "#1A1A1A"), ("white", "#FFFFFF"), ("mid grey", "#9A9A9A"))),
        Palette("monochrome_grey", "Soft greys", (("charcoal", "#3C3F42"), ("dove grey", "#8A8F94"), ("pale grey", "#E3E5E7"))),
        Palette("champagne_ivory", "Ivory and champagne", (("ivory", "#F7F1E3"), ("champagne", "#E3CFA8"), ("soft gold", "#C8A55A"))),
        Palette("burgundy_gold", "Burgundy and gold", (("burgundy", "#6E1F2F"), ("gold", "#C8A55A"), ("cream", "#F4ECDD"))),
        Palette("royal_blue_silver", "Royal blue and silver", (("royal blue", "#2846AA"), ("silver", "#C0C4CC"), ("white", "#FFFFFF"))),
        Palette("forest_gold", "Forest green and gold", (("forest green", "#1F4D36"), ("gold", "#C8A55A"), ("ivory", "#F5F2EA"))),
        Palette("teal_gold", "Teal and gold", (("teal", "#1F7A7A"), ("gold", "#C8A55A"), ("warm white", "#F6EFE7"))),
        Palette("dusty_rose_sage", "Dusty rose and sage", (("dusty rose", "#D4A5A5"), ("sage green", "#9CAF88"), ("cream", "#F3EEDC"))),
        Palette("lavender_grey", "Lavender and grey", (("lavender", "#C8B8DC"), ("dove grey", "#8A8F94"), ("soft white", "#F7F5FA"))),
        Palette("black_gold", "Black and gold", (("black", "#1A1A1A"), ("gold", "#C8A55A"), ("ivory", "#F5F2EA"))),
        Palette("red_gold", "Red and gold", (("deep red", "#B22A2F"), ("gold", "#C8A55A"), ("cream", "#F4ECDD"))),
        Palette("white_silver", "White and silver", (("white", "#FFFFFF"), ("silver", "#C0C0C0"), ("pale grey", "#E3E5E7"))),
        Palette("peach_cream", "Peach and cream", (("peach", "#F4B9A0"), ("cream", "#F3EEDC"), ("warm tan", "#C4A070"))),
        Palette("earth_tones", "Earth tones", (("clay", "#A9583A"), ("olive green", "#6E7F5A"), ("sand", "#EADFCF"))),
        Palette("pastel_mix", "Soft pastels", (("pastel pink", "#F4C7D3"), ("mint", "#C9E8D6"), ("baby blue", "#C5DDF0"))),
        Palette("midnight_rose", "Midnight blue and rose gold", (("midnight blue", "#141B3A"), ("rose gold", "#B76E79"), ("soft cream", "#F5F0EA"))),
        Palette("fuchsia_orange", "Fuchsia and orange", (("fuchsia", "#D61F7E"), ("orange", "#E67828"), ("gold", "#C8A55A"))),
        Palette("lemon_grey", "Lemon and grey", (("lemon yellow", "#F2D94E"), ("dove grey", "#8A8F94"), ("white", "#FFFFFF"))),
        Palette("red_black_coral", "Red, black and coral", (("red", "#C62828"), ("black", "#1A1A1A"), ("coral", "#E5735C"))),
        Palette("white_greenery", "White and greenery", (("white", "#FFFFFF"), ("leaf green", "#5B8C5A"), ("soft cream", "#F3EEDC"))),
        Palette("mint_blush", "Mint and blush", (("mint", "#BEE6D0"), ("blush pink", "#E8C4C0"), ("cream", "#FAF6F0"))),
        Palette("copper_charcoal", "Copper and charcoal", (("copper", "#B87333"), ("charcoal", "#3C3F42"), ("warm white", "#F6EFE7"))),
        Palette("sunset", "Sunset tones", (("burnt orange", "#BE5523"), ("amber", "#E8A33D"), ("deep plum", "#5B2A4A"))),
    ]
}

# Rough names so the image model gets words as well as hex codes for custom colours.
_NAMED = {
    "black": (26, 26, 26), "charcoal": (60, 63, 66), "grey": (128, 128, 128), "silver": (192, 192, 192),
    "white": (255, 255, 255), "ivory": (245, 242, 234), "cream": (243, 238, 220), "beige": (216, 201, 176),
    "sand": (234, 223, 207), "taupe": (139, 125, 107), "brown": (107, 74, 51), "chocolate": (75, 46, 31),
    "tan": (196, 160, 112), "gold": (200, 165, 90), "mustard": (201, 154, 46), "yellow": (240, 200, 40),
    "orange": (230, 120, 40), "burnt orange": (190, 85, 35), "terracotta": (181, 88, 58), "coral": (229, 115, 92),
    "red": (200, 40, 40), "burgundy": (110, 25, 40), "claret": (140, 47, 57), "pink": (240, 140, 180),
    "blush pink": (232, 196, 192), "magenta": (214, 31, 126), "plum": (91, 42, 74), "purple": (110, 60, 150),
    "lilac": (200, 180, 220), "navy": (31, 42, 68), "royal blue": (40, 70, 170), "blue": (62, 106, 138),
    "sky blue": (150, 200, 230), "teal": (31, 122, 122), "turquoise": (60, 190, 180), "emerald green": (30, 91, 69),
    "green": (60, 130, 70), "olive green": (110, 127, 90), "sage green": (156, 175, 136), "mint": (190, 230, 200),
}


def _rgb(hex_code: str) -> tuple[int, int, int]:
    return tuple(int(hex_code[i : i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def colour_name(hex_code: str) -> str:
    r, g, b = _rgb(hex_code)
    return min(_NAMED, key=lambda n: (r - _NAMED[n][0]) ** 2 + (g - _NAMED[n][1]) ** 2 + (b - _NAMED[n][2]) ** 2)


def parse_custom(colours: str | list[str] | None) -> list[str]:
    """Accepts '#1F2A44,#C8A55A' or a list. Returns upper-case '#RRGGBB' codes."""
    items = colours.split(",") if isinstance(colours, str) else list(colours or [])
    codes = []
    for raw in (c.strip() for c in items):
        if not raw:
            continue
        match = _HEX.match(raw)
        if not match:
            raise InvalidPalette(f"'{raw}' is not a colour code like #1F2A44.")
        code = "#" + match.group(1).upper()
        if code not in codes:
            codes.append(code)
    if not codes:
        raise InvalidPalette("Choose at least one colour for a custom palette.")
    if len(codes) > MAX_CUSTOM_COLOURS:
        raise InvalidPalette(f"Choose up to {MAX_CUSTOM_COLOURS} colours.")
    return codes


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def palette_instruction(palette: str | None, colours: str | list[str] | None = None) -> tuple[str, str]:
    """Returns (prompt line, short label for the UI)."""
    key = (palette or AUTO).strip().lower()
    if key == AUTO:
        return "Choose a colour palette that suits this style and the room's light.", "Auto colours"
    if key == CUSTOM:
        codes = parse_custom(colours)
        named = [f"{colour_name(c)} ({c})" for c in codes]
        return (
            f"Use this colour palette as the main colours, with neutrals only as needed: {_join(named)}.",
            "Custom: " + ", ".join(codes),
        )
    preset = PRESETS.get(key)
    if not preset:
        raise InvalidPalette(f"Unknown palette '{palette}'.")
    named = [f"{name} ({hex_code})" for name, hex_code in preset.colours]
    return (
        f"Use this colour palette as the main colours, with neutrals only as needed: {_join(named)}.",
        preset.name,
    )


def list_palettes() -> list[Palette]:
    return list(PRESETS.values())


def _saturation(rgb: tuple[int, int, int]) -> float:
    hi, lo = max(rgb), min(rgb)
    return 0.0 if hi == 0 else (hi - lo) / hi


def extract_palette(image, count: int = MAX_CUSTOM_COLOURS) -> list[str]:
    """Pick the main colours from a photo of fabric (aso-ebi, a swatch, a dress...).

    Dominant colours win, but vivid colours are favoured over greys and whites, which are
    usually the background or the wall behind the fabric.
    """
    from PIL import Image

    small = image.convert("RGB")
    small.thumbnail((200, 200))
    quantised = small.quantize(colors=10, method=Image.Quantize.MEDIANCUT)
    palette = quantised.getpalette() or []
    counts = sorted(quantised.getcolors() or [], reverse=True)

    candidates = []
    for pixels, index in counts:
        rgb = tuple(palette[index * 3 : index * 3 + 3])
        if len(rgb) != 3:
            continue
        score = pixels * (0.35 + _saturation(rgb))
        candidates.append((score, rgb))
    candidates.sort(reverse=True)

    chosen: list[tuple[int, int, int]] = []
    for _, rgb in candidates:
        if all(sum((a - b) ** 2 for a, b in zip(rgb, c)) > 55**2 for c in chosen):
            chosen.append(rgb)
        if len(chosen) == count:
            break
    return ["#{:02X}{:02X}{:02X}".format(*rgb) for rgb in chosen]
