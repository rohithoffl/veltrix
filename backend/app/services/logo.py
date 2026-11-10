"""
Gym logos. An uploaded image is never stored or served as it arrived: it is decoded, checked, shrunk and
re-encoded to PNG and WebP, which drops any hidden data and anything that is not really an image.
SVG is refused on purpose, because an SVG can carry scripts.
"""
import base64
import hashlib
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 1_000_000
MAX_SIDE_PX = 4000
OUT_SIDE_PX = 512
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}

Image.MAX_IMAGE_PIXELS = MAX_SIDE_PX * MAX_SIDE_PX  # refuse decompression bombs before decoding


def process_logo(data_url: str, side: int = OUT_SIDE_PX, what: str = "logo") -> tuple[bytes, bytes, str]:
    """Returns (png, webp, etag) for a data URL, or raises 422 with a message the owner can act on.
    Also used for the gym's UPI scanner image, which needs a larger size (`side`) to stay scannable."""
    try:
        head, b64 = data_url.split(",", 1)
        if not head.startswith("data:image/"):
            raise ValueError
        raw = base64.b64decode(b64, validate=True)
    except (ValueError, base64.binascii.Error):
        raise HTTPException(422, "That image couldn't be read. Use a PNG, JPG or WebP file.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(422, f"The {what} is too large. Use an image under 1 MB.")
    try:
        img = Image.open(BytesIO(raw))
        if img.format not in ALLOWED_FORMATS:
            raise HTTPException(422, f"Use a PNG, JPG or WebP {what} (SVG and GIF are not accepted).")
        if max(img.size) > MAX_SIDE_PX:
            raise HTTPException(422, f"The {what} is larger than {MAX_SIDE_PX} pixels on a side. Please shrink it.")
        img.load()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
        raise HTTPException(422, "That file isn't a valid image.")
    img = ImageOps.exif_transpose(img).convert("RGBA")
    img.thumbnail((side, side), Image.LANCZOS)
    png, webp = BytesIO(), BytesIO()
    img.save(png, "PNG", optimize=True)
    img.save(webp, "WEBP", quality=88, method=4)
    etag = hashlib.sha256(png.getvalue()).hexdigest()[:16]
    return png.getvalue(), webp.getvalue(), etag
