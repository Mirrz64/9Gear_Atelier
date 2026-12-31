"""Style library: loads styles.yaml and builds prompts for each mode."""

import re
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

import yaml

MODES = ("interior", "event")
_ROOM_PATTERN = re.compile(r"^[A-Za-z][A-Za-z \-']{0,39}$")


class StyleNotFound(ValueError):
    """Raised when a mode or style key is not in the library."""


class InvalidRoomType(ValueError):
    """Raised when a room type is empty, too long or contains odd characters."""


class InvalidInstruction(ValueError):
    """Raised when a refine instruction is empty or too long."""


MAX_INSTRUCTION_CHARS = 300


@dataclass(frozen=True)
class Style:
    key: str
    mode: str
    name: str
    details: str
    group: str = ""


MAX_VARIATIONS = 3
# Each option in a batch gets its own nudge so the options don't come back near-identical.
VARIATION_LINES = (
    "",
    "Make this option a clearly different take on the same style from the most obvious version: "
    "a different layout, different statement pieces and different accent details.",
    "Make this option the boldest interpretation of the style: more dramatic statement pieces, "
    "richer textures and stronger contrast, while staying tasteful and realistic.",
)


@lru_cache(maxsize=1)
def _library() -> dict:
    text = resources.files("atelier_engine").joinpath("styles.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def list_styles(mode: str | None = None) -> list[Style]:
    modes = [mode] if mode else list(MODES)
    styles = []
    for m in modes:
        if m not in _library()["modes"]:
            raise StyleNotFound(f"Unknown mode: {m}")
        for key, s in _library()["modes"][m]["styles"].items():
            styles.append(
                Style(key=key, mode=m, name=s["name"], details=s["details"], group=s.get("group", ""))
            )
    return styles


def get_style(mode: str, key: str) -> Style:
    for style in list_styles(mode):
        if style.key == key:
            return style
    raise StyleNotFound(f"Unknown style '{key}' for mode '{mode}'")


def clean_room_type(room_type: str | None) -> str:
    """Room type goes into the prompt, so keep it to a short plain phrase."""
    value = " ".join((room_type or "").split()).lower() or "room"
    if not _ROOM_PATTERN.match(value):
        raise InvalidRoomType(
            "Room type must be 1-40 letters, spaces, hyphens or apostrophes, e.g. 'living room'"
        )
    return value


def list_groups(mode: str) -> list[str]:
    if mode not in _library()["modes"]:
        raise StyleNotFound(f"Unknown mode: {mode}")
    return list(_library()["modes"][mode].get("groups", []))


def build_prompt(
    mode: str,
    style_key: str,
    room_type: str | None = "room",
    colour_line: str = "",
    variant: int = 0,
) -> str:
    style = get_style(mode, style_key)
    template = _library()["modes"][mode]["template"]
    text = template.format(
        style_name=style.name,
        style_details=style.details,
        room_type=clean_room_type(room_type),
        colour_line=colour_line,
        variation_line=VARIATION_LINES[variant % len(VARIATION_LINES)],
    )
    return "\n".join(line for line in text.splitlines() if line.strip()).strip()


def clean_instruction(instruction: str | None) -> str:
    """One plain sentence or two describing the change, e.g. 'make the sofa emerald green'."""
    value = " ".join((instruction or "").split())
    if len(value) < 3:
        raise InvalidInstruction("Describe the change you want, for example 'make the sofa emerald green'.")
    if len(value) > MAX_INSTRUCTION_CHARS:
        raise InvalidInstruction(f"Keep the change under {MAX_INSTRUCTION_CHARS} characters.")
    return value


def build_refine_prompt(instruction: str, mode: str, room_type: str | None = "room") -> str:
    if mode not in MODES:
        raise StyleNotFound(f"Unknown mode: {mode}")
    space = "event venue" if mode == "event" else clean_room_type(room_type)
    return _library()["refine"]["template"].format(
        space=space, instruction=clean_instruction(instruction)
    ).strip()


def build_topdown_prompt(mode: str, style_key: str, room_type: str | None = "room", colour_line: str = "") -> str:
    style = get_style(mode, style_key)
    text = _library()["topdown"]["template"].format(
        room_type=clean_room_type(room_type), style_name=style.name, style_details=style.details,
        colour_line=colour_line,
    )
    return "\n".join(line for line in text.splitlines() if line.strip()).strip()
