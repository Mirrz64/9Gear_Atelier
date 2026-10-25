"""High-level entry point: photo bytes + style choice -> designed image."""

from dataclasses import dataclass

from PIL import Image

from .images import load_image
from .router import Attempt, ModelRouter
from .styles import build_prompt, build_refine_prompt, clean_instruction, clean_room_type, get_style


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


def validate_request(mode: str, style: str, room_type: str | None) -> str:
    """Check the choices before spending money on a model call. Returns the cleaned room type."""
    get_style(mode, style)
    return clean_room_type(room_type)


def generate_design(
    image_bytes: bytes,
    mode: str,
    style: str,
    room_type: str | None,
    router: ModelRouter,
) -> DesignResult:
    room = validate_request(mode, style, room_type)
    original = load_image(image_bytes)
    prompt = build_prompt(mode, style, room)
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
    )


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
