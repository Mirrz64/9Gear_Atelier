import os
import tempfile
from io import BytesIO

from PIL import Image

from .base import ProviderError, ProviderNotConfigured


class SeedreamProvider:
    """Seedream image editing, hosted on fal.ai."""

    name = "seedream"

    def __init__(self, model: str | None = None):
        if not os.getenv("FAL_KEY"):
            raise ProviderNotConfigured("FAL_KEY is not set")
        try:
            import fal_client
            import httpx
        except ImportError as exc:
            raise ProviderNotConfigured("Install the 'fal-client' and 'httpx' packages") from exc
        self._fal = fal_client
        self._httpx = httpx
        self.model = model or os.getenv("FAL_SEEDREAM_MODEL", "fal-ai/bytedance/seedream/v4/edit")

    def edit(self, image: Image.Image, prompt: str, reference: Image.Image | None = None) -> Image.Image:
        tmp_path = reference_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                image.save(tmp, format="PNG")
                tmp_path = tmp.name
            urls = [self._fal.upload_file(tmp_path)]
            if reference is not None:
                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                    reference.save(tmp, format="PNG")
                    reference_path = tmp.name
                urls.append(self._fal.upload_file(reference_path))
            result = self._fal.subscribe(self.model, arguments={"prompt": prompt, "image_urls": urls})
            r = self._httpx.get(result["images"][0]["url"], timeout=120)
            r.raise_for_status()
            return Image.open(BytesIO(r.content))
        except Exception as exc:
            raise ProviderError(f"Seedream: {type(exc).__name__}: {exc}") from exc
        finally:
            for path in (tmp_path, reference_path):
                if path and os.path.exists(path):
                    os.remove(path)
