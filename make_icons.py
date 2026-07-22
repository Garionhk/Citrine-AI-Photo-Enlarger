#!/usr/bin/env python3
"""Generate the Citrine Photo icon pack from the master icon.png.

Source: icon.png (repo root) — a square RGBA image with transparent rounded
corners. Produces:

    citrine/resources/icon.ico      multi-size Windows icon (exe + window)
    citrine/resources/icon.png      256px app/window icon (bundled at runtime)
    icons/icon_<N>.png              PNG pack (16 … 1024)
    icons/icon.ico                  copy of the .ico for convenience

Run standalone (`python make_icons.py`) or via build_portable.py, which calls
build_all() before PyInstaller so the exe embeds the icon.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
MASTER = ROOT / "icon.png"
RES_DIR = ROOT / "citrine" / "resources"
PACK_DIR = ROOT / "icons"

ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]
PNG_SIZES = [16, 24, 32, 48, 64, 128, 256, 512, 1024]


def _load_master() -> Image.Image:
    if not MASTER.exists():
        raise SystemExit(f"master icon not found: {MASTER}")
    im = Image.open(MASTER).convert("RGBA")
    w, h = im.size
    if w != h:  # pad to a centered square, transparent fill
        side = max(w, h)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.paste(im, ((side - w) // 2, (side - h) // 2), im)
        im = sq
    return im


def build_all() -> Path:
    master = _load_master()
    RES_DIR.mkdir(parents=True, exist_ok=True)
    PACK_DIR.mkdir(parents=True, exist_ok=True)

    # high-quality per-size frames (LANCZOS from the full-res master)
    frames = {s: master.resize((s, s), Image.Resampling.LANCZOS)
              for s in sorted(set(ICO_SIZES + PNG_SIZES))}

    # PNG pack
    for s in PNG_SIZES:
        frames[s].save(PACK_DIR / f"icon_{s}.png")

    # multi-size .ico built from the crisp per-size frames
    ico_res = RES_DIR / "icon.ico"
    base = frames[max(ICO_SIZES)]
    base.save(ico_res, format="ICO",
              sizes=[(s, s) for s in ICO_SIZES],
              append_images=[frames[s] for s in ICO_SIZES if s != max(ICO_SIZES)])
    shutil.copyfile(ico_res, PACK_DIR / "icon.ico")

    # 256px app/window icon bundled with the app
    frames[256].save(RES_DIR / "icon.png")

    print(f"icon.ico     -> {ico_res}")
    print(f"icon.png     -> {RES_DIR / 'icon.png'} (256px)")
    print(f"PNG pack     -> {PACK_DIR}/ ({', '.join(str(s) for s in PNG_SIZES)})")
    return ico_res


if __name__ == "__main__":
    build_all()
