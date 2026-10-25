import pytest
from PIL import Image

from atelier_engine import WalkthroughError, build_walkthrough_prompt, make_walkthrough
from atelier_engine.providers.fal_video import FalVideoProvider


class FakeVideo:
    name = "fake-video"

    def __init__(self, data=b"\x00\x00\x00\x18ftypmp42"):
        self.data = data
        self.prompts = []

    def animate(self, image, prompt):
        self.prompts.append(prompt)
        return self.data


def test_interior_prompt_names_the_room_and_keeps_design():
    prompt = build_walkthrough_prompt("interior", "Living Room")
    assert "living room" in prompt
    assert "exactly as shown" in prompt
    assert "No people" in prompt


def test_event_prompt_mentions_venue():
    assert "event venue" in build_walkthrough_prompt("event", "bedroom")


def test_make_walkthrough_returns_video():
    provider = FakeVideo()
    result = make_walkthrough(Image.new("RGB", (64, 48)), "interior", "bedroom", provider)
    assert result.video.startswith(b"\x00\x00\x00\x18ftyp")
    assert result.provider == "fake-video"
    assert "bedroom" in provider.prompts[0]


def test_empty_video_is_an_error():
    with pytest.raises(WalkthroughError):
        make_walkthrough(Image.new("RGB", (64, 48)), "event", None, FakeVideo(data=b""))


def test_video_url_shapes():
    assert FalVideoProvider._video_url({"video": {"url": "https://x/v.mp4"}}) == "https://x/v.mp4"
    assert FalVideoProvider._video_url({"videos": [{"url": "https://x/w.mp4"}]}) == "https://x/w.mp4"
    with pytest.raises(WalkthroughError):
        FalVideoProvider._video_url({"images": []})
