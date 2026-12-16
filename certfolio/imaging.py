"""Pillow helpers. Re-encoding strips EXIF/metadata and neutralises odd image payloads."""
from __future__ import annotations

import io
import warnings

from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 50_000_000


def _open_rgb(data: bytes) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # decompression-bomb warnings become errors
            img = Image.open(io.BytesIO(data))
            img.load()
            img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[-1])
            return bg
        return img.convert("RGB")
    except Exception as exc:  # PIL raises many unrelated types for bad input
        raise ValueError(f"unreadable image: {type(exc).__name__}") from exc


def to_llm_jpeg(data: bytes, max_side: int = 1600) -> bytes:
    img = _open_rgb(data)
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def make_thumbnail(data: bytes, width: int = 480) -> bytes:
    img = _open_rgb(data)
    if img.width > width:
        img = img.resize((width, max(1, round(img.height * width / img.width))), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=80)
    return buf.getvalue()
