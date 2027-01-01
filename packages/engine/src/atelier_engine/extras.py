"""Lighting and drapery add-ons a designer can ask for on top of a style, such as fairy lights or ceiling drapes.

Each add-on is one careful sentence added to the design prompt. The list is fixed, so nothing a person types
reaches the model through this path."""

from __future__ import annotations

from dataclasses import dataclass


class InvalidExtras(ValueError):
    """An add-on that isn't in the list."""


@dataclass(frozen=True)
class Extra:
    key: str
    label: str
    group: str
    sentence: str
    modes: tuple[str, ...] = ("interior", "event")


EXTRAS: tuple[Extra, ...] = (
    Extra("fairy_lights", "Fairy lights", "Lighting",
          "Add warm white string fairy lights, draped along walls, beams or tables."),
    Extra("uplighting", "Coloured uplighting", "Lighting",
          "Add soft coloured uplighting washing the walls, in a colour that suits the palette.", ("event",)),
    Extra("chandeliers", "Chandeliers", "Lighting",
          "Hang elegant chandeliers or statement pendant lights from the ceiling."),
    Extra("candles", "Candlelight", "Lighting",
          "Add candles and lanterns for a warm, flickering glow."),
    Extra("spotlights", "Stage spotlights", "Lighting",
          "Add focused spotlights that pick out the stage, table centrepieces or focal wall.", ("event",)),
    Extra("ceiling_drapes", "Ceiling drapes", "Drapery",
          "Add soft fabric drapes swagged across the ceiling.", ("event",)),
    Extra("wall_drapes", "Wall drapes", "Drapery",
          "Dress the walls with floor-length draped fabric panels."),
    Extra("backdrop", "Draped backdrop", "Drapery",
          "Add a draped fabric backdrop behind the focal point, such as the stage, high table or altar.", ("event",)),
    Extra("curtains", "Full-length curtains", "Drapery",
          "Hang full-length curtains at the windows in a fabric that suits the style.", ("interior",)),
    Extra("florals", "Floral centrepieces", "Florals and feature pieces",
          "Add fresh floral centrepieces and flower arrangements.", ("event",)),
    Extra("flower_wall", "Flower wall", "Florals and feature pieces",
          "Add a flower wall as a feature backdrop.", ("event",)),
    Extra("balloon_arch", "Balloon arch", "Florals and feature pieces",
          "Add an organic balloon arch in colours from the palette.", ("event",)),
)
BY_KEY = {e.key: e for e in EXTRAS}
MAX_EXTRAS = 6


def list_extras(mode: str) -> list[Extra]:
    return [e for e in EXTRAS if mode in e.modes]


def parse_extras(value, mode: str) -> list[str]:
    """Turn 'fairy_lights,curtains' (or a list) into checked keys, in the order given and without repeats."""
    raw = value if isinstance(value, (list, tuple)) else str(value or "").split(",")
    keys: list[str] = []
    for item in raw:
        key = str(item).strip().lower()
        if not key or key in keys:
            continue
        extra = BY_KEY.get(key)
        if extra is None or mode not in extra.modes:
            raise InvalidExtras(f"'{key}' isn't an add-on for {mode} designs.")
        keys.append(key)
    if len(keys) > MAX_EXTRAS:
        raise InvalidExtras(f"Choose up to {MAX_EXTRAS} add-ons.")
    return keys


def extras_instruction(keys: list[str]) -> str:
    """The sentences to add to the prompt, or an empty string."""
    return " ".join(BY_KEY[k].sentence for k in keys if k in BY_KEY)
