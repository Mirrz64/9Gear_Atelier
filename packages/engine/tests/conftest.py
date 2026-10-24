from io import BytesIO

import pytest
from PIL import Image

from atelier_engine.providers import ProviderError


class FakeProvider:
    """Stands in for a real model: returns a solid colour image or fails."""

    def __init__(self, name="fake", fail=False, colour=(200, 50, 50)):
        self.name = name
        self.fail = fail
        self.colour = colour
        self.calls = []

    def edit(self, image, prompt):
        self.calls.append(prompt)
        if self.fail:
            raise ProviderError(f"{self.name} is down")
        return Image.new("RGB", image.size, self.colour)


def jpeg_bytes(size=(800, 600)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, (120, 120, 120)).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def photo():
    return jpeg_bytes()
