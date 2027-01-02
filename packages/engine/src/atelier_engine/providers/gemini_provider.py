import os
from io import BytesIO

from PIL import Image

from .base import ProviderError, ProviderNotConfigured


class GeminiProvider:
    name = "gemini"

    def __init__(self, model: str | None = None, api_key: str | None = None):
        api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ProviderNotConfigured("GEMINI_API_KEY is not set")
        try:
            from google import genai
        except ImportError as exc:
            raise ProviderNotConfigured("Install the 'google-genai' package") from exc
        self.model = model or os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
        self._client = genai.Client(api_key=api_key)

    def edit(self, image: Image.Image, prompt: str, reference: Image.Image | None = None) -> Image.Image:
        try:
            resp = self._client.models.generate_content(model=self.model, contents=[prompt, image] if reference is None else [prompt, image, reference])
        except Exception as exc:
            raise ProviderError(f"Gemini: {type(exc).__name__}: {exc}") from exc
        for part in resp.candidates[0].content.parts:
            inline = getattr(part, "inline_data", None)
            if inline is not None and inline.data:
                return Image.open(BytesIO(inline.data))
        raise ProviderError("Gemini replied without an image (text only or blocked)")
