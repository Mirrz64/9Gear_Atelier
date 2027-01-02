import base64
import os
from io import BytesIO

from PIL import Image

from ..images import to_png_bytes
from .base import ProviderError, ProviderNotConfigured


class OpenAIProvider:
    name = "openai"

    def __init__(self, model: str | None = None, api_key: str | None = None):
        api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ProviderNotConfigured("OPENAI_API_KEY is not set")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ProviderNotConfigured("Install the 'openai' package") from exc
        self.model = model or os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2")
        self._client = OpenAI(api_key=api_key)

    def edit(self, image: Image.Image, prompt: str, reference: Image.Image | None = None) -> Image.Image:
        try:
            files = ("input.png", to_png_bytes(image), "image/png")
            if reference is not None:
                files = [files, ("reference.png", to_png_bytes(reference), "image/png")]
            resp = self._client.images.edit(
                model=self.model,
                image=files,
                prompt=prompt,
                size="auto",
            )
            return Image.open(BytesIO(base64.b64decode(resp.data[0].b64_json)))
        except Exception as exc:
            raise ProviderError(f"OpenAI: {type(exc).__name__}: {exc}") from exc
