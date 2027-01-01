"""High-level entry point: photo bytes + style choice -> designed image."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from PIL import Image

from .colours import palette_instruction
from .extras import extras_instruction, parse_extras
from .images import load_image
from .router import AllProvidersFailed, Attempt, ModelRouter
from .styles import (
    MAX_VARIATIONS, build_prompt, build_refine_prompt, clean_instruction, clean_room_type, get_style,
)


class InvalidVariations(ValueError):
    """Number of options requested is out of range."""


@dataclass
class DesignResult:
    original: Image.Image
    image: Image.Image
    prompt: str
    mode: str
    style: str
    room_type: str
    provider: str
    seconds: float
    attempts: list[Attempt]
    instruction: str | None = None
    palette: str = "Auto colours"
    variant: int = 1


def validate_request(mode: str, style: str, room_type: str | None) -> str:
    """Check the choices before spending money on a model call. Returns the cleaned room type."""
    get_style(mode, style)
    return clean_room_type(room_type)


@dataclass
class DesignBatch:
    designs: list[DesignResult]
    failed: list[Attempt] = field(default_factory=list)


def check_variations(count: int) -> int:
    if not 1 <= count <= MAX_VARIATIONS:
        raise InvalidVariations(f"Choose between 1 and {MAX_VARIATIONS} options.")
    return count


def generate_designs(
    image_bytes: bytes,
    mode: str,
    style: str,
    room_type: str | None,
    router: ModelRouter,
    count: int = 2,
    palette: str | None = "auto",
    colours: str | list[str] | None = None,
    context: str = "",
    extras: str | list[str] | None = None,
) -> DesignBatch:
    """Make `count` different options in parallel. Partial success still returns what worked."""
    room = validate_request(mode, style, room_type)
    count = check_variations(count)
    colour_line, palette_label = palette_instruction(palette, colours)
    extra_line = extras_instruction(parse_extras(extras, mode))
    original = load_image(image_bytes)

    def one(variant: int) -> DesignResult:
        prompt = build_prompt(mode, style, room, colour_line, variant)
        if extra_line:
            prompt = f"{prompt}\nAlso add: {extra_line}"
        if context:
            prompt = f"{prompt}\n{context}"
        result = router.edit(original, prompt)
        return DesignResult(
            original=original,
            image=result.image,
            prompt=prompt,
            mode=mode,
            style=style,
            room_type=room,
            provider=result.provider,
            seconds=result.seconds,
            attempts=result.attempts,
            palette=palette_label,
            variant=variant + 1,
        )

    designs: list[DesignResult] = []
    failed: list[Attempt] = []
    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(one, v) for v in range(count)]
        for future in futures:
            try:
                designs.append(future.result())
            except AllProvidersFailed as exc:
                failed.extend(exc.attempts)
    if not designs:
        raise AllProvidersFailed(failed)
    return DesignBatch(designs=designs, failed=failed)


def generate_design(
    image_bytes: bytes,
    mode: str,
    style: str,
    room_type: str | None,
    router: ModelRouter,
) -> DesignResult:
    """Single option with automatic colours (kept for simple callers)."""
    return generate_designs(image_bytes, mode, style, room_type, router, count=1).designs[0]


def refine_design(
    current: Image.Image,
    instruction: str,
    mode: str,
    style: str,
    room_type: str | None,
    router: ModelRouter,
) -> DesignResult:
    """Apply one change to an existing design, keeping everything else."""
    instruction = clean_instruction(instruction)
    room = clean_room_type(room_type)
    prompt = build_refine_prompt(instruction, mode, room)
    result = router.edit(current, prompt)
    return DesignResult(
        original=current,
        image=result.image,
        prompt=prompt,
        mode=mode,
        style=style,
        room_type=room,
        provider=result.provider,
        seconds=result.seconds,
        attempts=result.attempts,
        instruction=instruction,
    )
