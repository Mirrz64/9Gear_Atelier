"""Walkthrough videos: a slow camera glide through a finished design."""

import time
from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from .styles import clean_room_type


class WalkthroughError(RuntimeError):
    """The video could not be generated."""


class VideoProvider(Protocol):
    name: str

    def animate(self, image: Image.Image, prompt: str, seconds: int | None = None) -> bytes:
        """Return MP4 bytes of a short video that starts from `image`, `seconds` long when the model allows it."""
        ...


@dataclass
class WalkthroughResult:
    video: bytes
    prompt: str
    provider: str
    seconds: float


def build_walkthrough_prompt(mode: str, room_type: str | None = "room") -> str:
    if mode == "event":
        subject = (
            "Slow, smooth cinematic camera glide through this decorated event venue at eye level, "
            "moving past the tables, florals and draping towards the stage or focal point."
        )
    else:
        subject = (
            f"Slow, smooth cinematic camera glide into this {clean_room_type(room_type)} at eye level, "
            "as if someone has just walked in and is looking around."
        )
    return (
        f"{subject} Keep the architecture, furniture, decor, colours and lighting exactly as shown. "
        "No people, no text, no new objects, no fast movement or cuts. "
        "Photorealistic, steady, like a high-end property or event showreel."
    )


def make_walkthrough(
    image: Image.Image, mode: str, room_type: str | None, provider: VideoProvider, seconds: int | None = None
) -> WalkthroughResult:
    prompt = build_walkthrough_prompt(mode, room_type)
    start = time.perf_counter()
    video = provider.animate(image, prompt) if seconds is None else provider.animate(image, prompt, seconds=seconds)
    if not video:
        raise WalkthroughError("The video service returned an empty file.")
    return WalkthroughResult(
        video=video,
        prompt=prompt,
        provider=provider.name,
        seconds=round(time.perf_counter() - start, 1),
    )
