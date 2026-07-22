"""Shared image-pipeline math (spec §5 / §6.3).

Pure numpy/Pillow — no ComfyUI, no torch. Both engines reuse:
  * target-megapixel scale calc (with 150MP cap)
  * 3x3 overlapped tiling (15% overlap, dims rounded to /8)
  * feathered reassembly (64px feather in overlap regions)
  * EXIF preservation via piexif
"""
from __future__ import annotations

import io
import logging
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image

log = logging.getLogger(__name__)

MAX_OUTPUT_MP = 150.0
Image.MAX_IMAGE_PIXELS = None  # we enforce our own cap


def compute_scale(orig_w: int, orig_h: int, target_mp: float) -> float:
    """scale = sqrt(target_mp * 1e6 / (w*h)), clamped so output <= 150MP."""
    if orig_w <= 0 or orig_h <= 0:
        return 1.0
    scale = math.sqrt(target_mp * 1e6 / (orig_w * orig_h))
    out_px = (orig_w * scale) * (orig_h * scale)
    if out_px > MAX_OUTPUT_MP * 1e6:
        scale = math.sqrt(MAX_OUTPUT_MP * 1e6 / (orig_w * orig_h))
    return scale


def predicted_dims(orig_w: int, orig_h: int, target_mp: float) -> tuple[int, int]:
    s = compute_scale(orig_w, orig_h, target_mp)
    return max(1, round(orig_w * s)), max(1, round(orig_h * s))


def _round8(x: int) -> int:
    return max(8, int(round(x / 8.0)) * 8)


@dataclass
class Tile:
    x: int          # left in the pre-scaled canvas
    y: int          # top
    w: int
    h: int
    col: int
    row: int


def plan_tiles(
    canvas_w: int, canvas_h: int, grid=(3, 3), overlap: float = 0.15
) -> list[Tile]:
    """Split canvas into grid tiles with fractional overlap.

    Port of TTP_Tile_image_size + TTP_Image_Tile_Batch: tiles overlap their
    neighbours by `overlap` of the base tile size; dims rounded to /8.
    """
    cols, rows = grid
    base_w = canvas_w / cols
    base_h = canvas_h / rows
    ov_w = base_w * overlap
    ov_h = base_h * overlap

    tiles: list[Tile] = []
    for r in range(rows):
        for c in range(cols):
            x0 = max(0, math.floor(c * base_w - ov_w))
            y0 = max(0, math.floor(r * base_h - ov_h))
            x1 = min(canvas_w, math.ceil((c + 1) * base_w + ov_w))
            y1 = min(canvas_h, math.ceil((r + 1) * base_h + ov_h))
            tw = _round8(x1 - x0)
            th = _round8(y1 - y0)
            tw = min(tw, canvas_w - x0)
            th = min(th, canvas_h - y0)
            tiles.append(Tile(x0, y0, tw, th, c, r))
    return tiles


def lanczos_resize(img: Image.Image, w: int, h: int) -> Image.Image:
    return img.resize((max(1, w), max(1, h)), Image.Resampling.LANCZOS)


def _feather_mask(w: int, h: int, feather: int) -> np.ndarray:
    """Ramp 0->1 over `feather` px on each edge; flat 1.0 in the middle."""
    fx = min(feather, w // 2) or 1
    fy = min(feather, h // 2) or 1
    ramp_x = np.ones(w, dtype=np.float32)
    ramp_x[:fx] = np.linspace(0.0, 1.0, fx, dtype=np.float32)
    ramp_x[-fx:] = np.linspace(1.0, 0.0, fx, dtype=np.float32)
    ramp_y = np.ones(h, dtype=np.float32)
    ramp_y[:fy] = np.linspace(0.0, 1.0, fy, dtype=np.float32)
    ramp_y[-fy:] = np.linspace(1.0, 0.0, fy, dtype=np.float32)
    return np.outer(ramp_y, ramp_x)


def reassemble(
    canvas_w: int, canvas_h: int, tiles: list[Tile],
    tile_imgs: list[Image.Image], feather: int = 64,
) -> Image.Image:
    """Feathered blend of restored tiles back into the full canvas (TTP_Image_Assy)."""
    acc = np.zeros((canvas_h, canvas_w, 3), dtype=np.float32)
    wsum = np.zeros((canvas_h, canvas_w, 1), dtype=np.float32)

    for tile, im in zip(tiles, tile_imgs):
        if im.size != (tile.w, tile.h):
            im = lanczos_resize(im, tile.w, tile.h)
        arr = np.asarray(im.convert("RGB"), dtype=np.float32)
        mask = _feather_mask(tile.w, tile.h, feather)[:, :, None]
        y0, x0 = tile.y, tile.x
        y1, x1 = y0 + tile.h, x0 + tile.w
        acc[y0:y1, x0:x1] += arr * mask
        wsum[y0:y1, x0:x1] += mask

    wsum = np.clip(wsum, 1e-6, None)
    out = (acc / wsum).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGB")


# --- EXIF ---------------------------------------------------------------------

def read_exif_bytes(path: str) -> bytes | None:
    try:
        import piexif
        exif = piexif.load(path)
        exif["0th"][piexif.ImageIFD.Software] = "Citrine Photo"
        return piexif.dump(exif)
    except Exception as e:  # image may have no EXIF
        log.debug("No EXIF read from %s: %s", path, e)
        return None


def save_image(
    img: Image.Image, out_path: str, fmt: str = "png",
    jpeg_quality: int = 95, exif_bytes: bytes | None = None,
) -> None:
    fmt = fmt.lower()
    params: dict = {}
    if fmt in ("jpg", "jpeg"):
        img = img.convert("RGB")
        params.update(quality=int(jpeg_quality), subsampling=0, optimize=True)
        if exif_bytes:
            params["exif"] = exif_bytes
        img.save(out_path, "JPEG", **params)
    else:
        if exif_bytes:
            params["exif"] = exif_bytes
        img.save(out_path, "PNG", **params)
