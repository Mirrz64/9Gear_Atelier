import pytest
from PIL import Image

from atelier_engine import WalkthroughError, build_walkthrough_prompt, make_walkthrough
from atelier_engine.providers.fal_video import FalVideoProvider


class FakeVideo:
    name = "fake-video"

    def __init__(self, data=b"\x00\x00\x00\x18ftypmp42"):
        self.data = data
        self.lengths = []
        self.prompts = []

    def animate(self, image, prompt, seconds=None):
        self.lengths.append(seconds)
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


def test_clip_length_is_passed_on_only_when_asked_for():
    from PIL import Image

    from atelier_engine import make_walkthrough

    video = FakeVideo()
    make_walkthrough(Image.new("RGB", (64, 48)), "interior", "bedroom", video)
    make_walkthrough(Image.new("RGB", (64, 48)), "interior", "bedroom", video, seconds=4)
    assert video.lengths == [None, 4]


def test_fal_settings_turn_sound_off_for_veo_and_set_the_length(monkeypatch):
    from atelier_engine.providers.fal_video import FalVideoProvider

    provider = FalVideoProvider.__new__(FalVideoProvider)
    provider.model = "fal-ai/veo3.1/image-to-video"
    provider.extra = {}
    assert provider._settings(6) == {"generate_audio": False, "duration": "6s"}
    assert provider._settings(None) == {"generate_audio": False}

    provider.extra = {"generate_audio": True}
    assert provider._settings(4)["generate_audio"] is True      # .env can switch sound back on

    provider.model = "fal-ai/some-other/image-to-video"
    provider.extra = {}
    monkeypatch.setenv("FAL_VIDEO_DURATION_FORMAT", "{seconds}")
    assert provider._settings(5) == {"duration": "5"}           # no Veo-only settings sent elsewhere
