"""Common interface every image-editing provider implements."""

from typing import Protocol

from PIL import Image


class ProviderError(RuntimeError):
    """A provider call failed."""


class ProviderNotConfigured(ProviderError):
    """The provider's API key or package is missing."""


class Provider(Protocol):
    name: str

    def edit(self, image: Image.Image, prompt: str, reference: Image.Image | None = None) -> Image.Image:
        """Return a new image of `image` edited according to `prompt`. A `reference` picture, when given,
        shows what the furniture and finishes should look like."""
        ...
