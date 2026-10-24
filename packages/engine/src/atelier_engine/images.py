"""Image loading and normalisation for uploads."""

from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_SIDE = 1536
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO"}  # MPO is how some phones save JPEGs
Image.MAX_IMAGE_PIXELS = 60_000_000  # guard against decompression bombs


class InvalidImage(ValueError):
    """Raised when uploaded bytes are not a usable photo."""


def load_image(data: bytes, max_side: int = MAX_SIDE) -> Image.Image:
    """Open, validate, fix phone rotation, convert to RGB and downscale."""
    if not data:
        raise InvalidImage("The file is empty.")
    try:
        img = Image.open(BytesIO(data))
        fmt = img.format
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise InvalidImage("The file is not a readable image.") from exc
    if fmt not in ALLOWED_FORMATS:
        raise InvalidImage(f"Unsupported image format: {fmt}. Use JPEG, PNG or WebP.")
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((max_side, max_side))
    return img


def to_png_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
