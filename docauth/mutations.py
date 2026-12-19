"""Degradations and edits applied to a rendered page.

Two groups:
  * capture problems (blur, glare, skew, low resolution, darkness) - what a
    phone camera does to a real photo;
  * tamper edits (white-out and retype, pasted seal, moved digits, a
    re-compressed patch) - what a forger does.

Edits are applied *after* the page has been through one JPEG round trip, so an
edited region really is double-compressed. That is what makes ELA meaningful
instead of noise.
"""
from __future__ import annotations

import io
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import synth


def jpeg_roundtrip(img: Image.Image, quality: int = 90) -> Image.Image:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


# --------------------------------------------------------------------------
# capture problems
# --------------------------------------------------------------------------
def blur(img: Image.Image, sigma: float = 2.4) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(sigma))


def glare(img: Image.Image, cx: int = 520, cy: int = 620, radius: int = 340,
          strength: float = 1.8) -> Image.Image:
    arr = np.asarray(img.convert("RGB")).astype(np.float32)
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    blob = np.clip(1.0 - d / radius, 0.0, 1.0) ** 0.7
    blob = np.clip(blob * strength, 0.0, 1.0)
    arr = arr + (255.0 - arr) * (blob ** 0.6)[..., None] * 1.05
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def skew(img: Image.Image, degrees: float = 9.0) -> Image.Image:
    return img.rotate(degrees, resample=Image.BICUBIC, fillcolor=(230, 228, 222), expand=False)


def low_resolution(img: Image.Image, target_width: int = 420) -> Image.Image:
    w, h = img.size
    small = img.resize((target_width, int(h * target_width / w)), Image.BILINEAR)
    return small


def darken(img: Image.Image, factor: float = 0.42) -> Image.Image:
    arr = np.asarray(img.convert("RGB")).astype(np.float32) * factor
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


# --------------------------------------------------------------------------
# tamper edits
# --------------------------------------------------------------------------
def _ink_extent(img: Image.Image, box: List[int]) -> List[int]:
    """Bounding box of the dark pixels inside a field region.

    Edits are placed on the ink, not on the whole field box: a forger paints
    over the letters, and the checks should see the same thing.
    """
    import numpy as np
    x0, y0, x1, y1 = [int(v) for v in box]
    crop = np.asarray(img.convert("L").crop((x0, y0, x1, y1)))
    dark = crop < 140
    if not dark.any():
        return [x0, y0, x1, y1]
    ys, xs = np.where(dark)
    return [x0 + int(xs.min()), y0 + int(ys.min()), x0 + int(xs.max()), y0 + int(ys.max())]


def _white_out(d: ImageDraw.ImageDraw, box: List[int], fill=(255, 255, 255)) -> None:
    x0, y0, x1, y1 = box
    d.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], fill=fill)


def change_name(img: Image.Image, box: List[int], new_text: str = "Vikram Rane") -> Image.Image:
    """White out a value and retype it in another font at another size."""
    out = img.copy()
    d = ImageDraw.Draw(out)
    ink = _ink_extent(out, box)
    _white_out(d, ink)
    f = synth.font("serif_bold", 23)
    d.text((ink[0], ink[1] - 3), new_text, font=f, fill=(20, 20, 24))
    return out


def alter_date(img: Image.Image, box: List[int], old: str, new: str) -> Image.Image:
    """Replace a date value: white-out plus a smaller monospaced retype."""
    out = img.copy()
    d = ImageDraw.Draw(out)
    ink = _ink_extent(out, box)
    _white_out(d, ink)
    f = synth.font("mono", 19)
    d.text((ink[0] + 2, ink[1] + 1), new, font=f, fill=(18, 18, 22))
    return out


def paste_seal(img: Image.Image, seal_box: List[int], dest: Tuple[int, int]) -> Image.Image:
    """Copy the seal and paste it somewhere else on the page."""
    out = img.copy()
    x0, y0, x1, y1 = seal_box
    patch = out.crop((x0, y0, x1, y1))
    out.paste(patch, (dest[0], dest[1]))
    return out


def copy_move_digits(img: Image.Image, box: List[int], offset: int = 14) -> Image.Image:
    """Copy a slice of the printed number and paste it over the digits after it."""
    out = img.copy()
    ix0, iy0, ix1, iy1 = _ink_extent(out, box)
    w = max(1, ix1 - ix0)
    cut_w = max(16, int(w * 0.30))
    src_x = ix0 + int(w * 0.40)
    patch = out.crop((src_x, iy0 - 2, src_x + cut_w, iy1 + 2))
    out.paste(patch, (src_x + offset, iy0 - 2))
    return out


def edit_patch(img: Image.Image, box: List[int], quality: int = 55) -> Image.Image:
    """Paste a re-compressed copy of a region back over itself."""
    out = img.copy()
    box = _ink_extent(out, box)
    crop = out.crop(tuple(box))
    buf = io.BytesIO()
    crop.save(buf, "JPEG", quality=quality)
    buf.seek(0)
    out.paste(Image.open(buf).convert("RGB"), (box[0], box[1]))
    return out


def overlay_smudge(img: Image.Image, box: List[int]) -> Image.Image:
    """Light eraser smudge across a value: a partly cleaned field."""
    out = img.copy()
    d = ImageDraw.Draw(out)
    x0, y0, x1, y1 = box
    d.rectangle([x0, y0 + 6, x1, y1 - 6], fill=(252, 252, 252))
    return out.filter(ImageFilter.GaussianBlur(0.6))
