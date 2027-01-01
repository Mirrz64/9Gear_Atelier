import json
import os
import tempfile

from PIL import Image

from ..video import WalkthroughError
from .base import ProviderNotConfigured

DEFAULT_MODEL = "fal-ai/veo3.1/image-to-video"


class FalVideoProvider:
    """Image-to-video on fal.ai. Model and extra settings come from .env so they can be swapped."""

    name = "fal-video"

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
        self.model = model or os.getenv("FAL_VIDEO_MODEL", DEFAULT_MODEL)
        try:
            self.extra = json.loads(os.getenv("FAL_VIDEO_ARGS", "{}") or "{}")
        except json.JSONDecodeError as exc:
            raise ProviderNotConfigured("FAL_VIDEO_ARGS must be valid JSON, e.g. {\"duration\": \"8s\"}") from exc

    @staticmethod
    def _video_url(result: dict) -> str:
        video = result.get("video")
        if isinstance(video, dict) and video.get("url"):
            return video["url"]
        videos = result.get("videos")
        if isinstance(videos, list) and videos and isinstance(videos[0], dict) and videos[0].get("url"):
            return videos[0]["url"]
        raise WalkthroughError(f"Unexpected response from {result.keys() if isinstance(result, dict) else result}")

    def _settings(self, seconds: int | None) -> dict:
        """Extra model settings. Veo makes sound by default, which doubles the price, so it is off
        unless FAL_VIDEO_ARGS turns it on. The clip length goes in as the model expects it
        (Veo wants "6s"; set FAL_VIDEO_DURATION_FORMAT="{seconds}" for models that want a bare number)."""
        args = dict(self.extra)
        if "veo" in self.model.lower():
            args.setdefault("generate_audio", False)
        if seconds:
            args["duration"] = os.getenv("FAL_VIDEO_DURATION_FORMAT", "{seconds}s").format(seconds=seconds)
        return args

    def animate(self, image: Image.Image, prompt: str, seconds: int | None = None) -> bytes:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                image.save(tmp, format="PNG")
                tmp_path = tmp.name
            url = self._fal.upload_file(tmp_path)
            result = self._fal.subscribe(
                self.model, arguments={"prompt": prompt, "image_url": url, **self._settings(seconds)}
            )
            r = self._httpx.get(self._video_url(result), timeout=300, follow_redirects=True)
            r.raise_for_status()
            return r.content
        except WalkthroughError:
            raise
        except Exception as exc:
            raise WalkthroughError(f"{self.model}: {type(exc).__name__}: {exc}") from exc
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
