from io import BytesIO

import pytest
from PIL import Image

from atelier_engine import InvalidImage, load_image


def _bytes(img, fmt):
    buf = BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def test_large_photo_is_downscaled():
    img = load_image(_bytes(Image.new("RGB", (4000, 3000)), "JPEG"))
    assert max(img.size) == 1536
    assert img.mode == "RGB"


def test_small_photo_is_not_upscaled():
    img = load_image(_bytes(Image.new("RGB", (640, 480)), "JPEG"))
    assert img.size == (640, 480)


def test_png_with_transparency_becomes_rgb():
    img = load_image(_bytes(Image.new("RGBA", (300, 200)), "PNG"))
    assert img.mode == "RGB"


def test_phone_rotation_is_applied():
    original = Image.new("RGB", (400, 200))
    exif = original.getexif()
    exif[0x0112] = 6  # orientation: rotate 90 degrees
    buf = BytesIO()
    original.save(buf, format="JPEG", exif=exif)
    assert load_image(buf.getvalue()).size == (200, 400)


@pytest.mark.parametrize("data", [b"", b"not an image at all"])
def test_garbage_is_rejected(data):
    with pytest.raises(InvalidImage):
        load_image(data)


def test_unsupported_format_is_rejected():
    with pytest.raises(InvalidImage):
        load_image(_bytes(Image.new("RGB", (50, 50)), "BMP"))
