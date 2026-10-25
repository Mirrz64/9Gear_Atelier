import base64
import os
from io import BytesIO

from PIL import Image

from .base import ProviderError, ProviderNotConfigured

SYSTEM = (
    "You are an experienced interior designer and event decorator who prepares "
    "itemised supplier lists from design images. You reply with JSON only."
)


class OpenAIAnalyst:
    """Reads a design image and returns the raw JSON decor list."""

    name = "openai"

    def __init__(self, model: str | None = None, api_key: str | None = None):
        api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ProviderNotConfigured("OPENAI_API_KEY is not set")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ProviderNotConfigured("Install the 'openai' package") from exc
        self.model = model or os.getenv("OPENAI_VISION_MODEL", "gpt-4.1-mini")
        self._client = OpenAI(api_key=api_key)

    def describe(self, image: Image.Image, prompt: str) -> str:
        buf = BytesIO()
        image.convert("RGB").save(buf, format="JPEG", quality=88)
        data_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": data_url}},
                        ],
                    },
                ],
                response_format={"type": "json_object"},
            )
            return resp.choices[0].message.content or ""
        except Exception as exc:
            raise ProviderError(f"OpenAI vision: {type(exc).__name__}: {exc}") from exc
