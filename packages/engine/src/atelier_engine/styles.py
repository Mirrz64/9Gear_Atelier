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


@dataclass(frozen=True)
class Style:
    key: str
    mode: str
    name: str
    details: str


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
            styles.append(Style(key=key, mode=m, name=s["name"], details=s["details"]))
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


def build_prompt(mode: str, style_key: str, room_type: str | None = "room") -> str:
    style = get_style(mode, style_key)
    template = _library()["modes"][mode]["template"]
    return template.format(
        style_name=style.name,
        style_details=style.details,
        room_type=clean_room_type(room_type),
    ).strip()
