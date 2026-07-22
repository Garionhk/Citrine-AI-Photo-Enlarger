"""SeedVR2 Pro engine — runs inside the *embedded* CPython, not the GUI exe.

This is extracted to `data/engines/seedvr2/engine.py` by the installer (spec §6.2
step 4). It reads ONE JSON request line from stdin and streams JSON events to
stdout (protocol per spec §4). It has no PySide6 / GUI imports — only torch,
numpy, Pillow, safetensors, gguf, einops (installed into the embedded env).

Pipeline is a native port of the ComfyUI workflow "Upscale_by_SeedVR2_v4"
(spec §6.3). The heavy model call is isolated in `_seedvr2_restore_tile()` — the
Phase-0 spike vendors the actual inference module from the
ComfyUI-SeedVR2_VideoUpscaler node (numz repo) or ByteDance's official repo and
wires it in there. Everything around it (scale calc, 3x3/15% tiling, 0.25x down
-> 4x up, feathered 64px reassembly, cleanup) is complete and ComfyUI-free.
"""
from __future__ import annotations

import gc
import json
import math
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

# The python.org *embeddable* build (python3xx._pth) does NOT add the script's
# own directory to sys.path, so sibling modules (seedvr2_infer, color_fix,
# vendor/…) aren't importable by default. Add this file's dir explicitly.
_ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

# Our stdout is a pipe, so Windows would pick cp1252 and blow up on any non-ASCII
# log text. Protocol JSON is ASCII-escaped, but be defensive for stderr too.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

import numpy as np
from PIL import Image

MAX_OUTPUT_MP = 150.0
Image.MAX_IMAGE_PIXELS = None


# ------------------------------------------------------------------ protocol io
def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def progress(stage: str, current: int, total: int) -> None:
    pct = round(100.0 * current / total, 1) if total else 0.0
    emit({"event": "progress", "stage": stage, "current": current,
          "total": total, "percent": pct})


def logmsg(msg: str, level: str = "info") -> None:
    emit({"event": "log", "level": level, "msg": msg})


# ------------------------------------------------------------------ pipeline math
@dataclass
class Tile:
    x: int
    y: int
    w: int
    h: int
    col: int
    row: int


def _round8(x: int) -> int:
    return max(8, int(round(x / 8.0)) * 8)


def compute_scale(w: int, h: int, target_mp: float) -> float:
    scale = math.sqrt(target_mp * 1e6 / (w * h))
    if (w * scale) * (h * scale) > MAX_OUTPUT_MP * 1e6:
        scale = math.sqrt(MAX_OUTPUT_MP * 1e6 / (w * h))
    return scale


def plan_tiles(cw: int, ch: int, grid=(3, 3), overlap=0.15) -> list[Tile]:
    cols, rows = grid
    bw, bh = cw / cols, ch / rows
    ow, oh = bw * overlap, bh * overlap
    tiles: list[Tile] = []
    for r in range(rows):
        for c in range(cols):
            x0 = max(0, math.floor(c * bw - ow))
            y0 = max(0, math.floor(r * bh - oh))
            x1 = min(cw, math.ceil((c + 1) * bw + ow))
            y1 = min(ch, math.ceil((r + 1) * bh + oh))
            tw = min(_round8(x1 - x0), cw - x0)
            th = min(_round8(y1 - y0), ch - y0)
            tiles.append(Tile(x0, y0, tw, th, c, r))
    return tiles


def lanczos(img: Image.Image, w: int, h: int) -> Image.Image:
    return img.resize((max(1, w), max(1, h)), Image.Resampling.LANCZOS)


def _feather_mask(w: int, h: int, feather: int) -> np.ndarray:
    fx = min(feather, w // 2) or 1
    fy = min(feather, h // 2) or 1
    rx = np.ones(w, np.float32); rx[:fx] = np.linspace(0, 1, fx); rx[-fx:] = np.linspace(1, 0, fx)
    ry = np.ones(h, np.float32); ry[:fy] = np.linspace(0, 1, fy); ry[-fy:] = np.linspace(1, 0, fy)
    return np.outer(ry, rx)


def reassemble(cw: int, ch: int, tiles: list[Tile], imgs: list[Image.Image],
               feather: int = 64) -> Image.Image:
    acc = np.zeros((ch, cw, 3), np.float32)
    wsum = np.zeros((ch, cw, 1), np.float32)
    for t, im in zip(tiles, imgs):
        if im.size != (t.w, t.h):
            im = lanczos(im, t.w, t.h)
        arr = np.asarray(im.convert("RGB"), np.float32)
        m = _feather_mask(t.w, t.h, feather)[:, :, None]
        acc[t.y:t.y + t.h, t.x:t.x + t.w] += arr * m
        wsum[t.y:t.y + t.h, t.x:t.x + t.w] += m
    return Image.fromarray((acc / np.clip(wsum, 1e-6, None)).clip(0, 255).astype(np.uint8), "RGB")


# ------------------------------------------------------------------ model hooks
MODEL_FILES = {
    "7b_q4": "seedvr2_ema_7b-Q4_K_M.gguf",
    "3b_q4": "seedvr2_ema_3b-Q4_K_M.gguf",
}


class SeedVR2Model:
    """Thin wrapper over seedvr2_infer.Runner (the vendoring seam).

    Resolves weight paths + device, builds the Runner, and exposes the backend
    name so the smoke/log shows whether the real model or the fallback is active.
    """

    def __init__(self, model_key: str, low_vram: bool, seed: int,
                 force_fallback: bool = False):
        self.model_key = model_key if model_key in MODEL_FILES else "7b_q4"
        self.low_vram = low_vram
        self.seed = seed
        self.force_fallback = force_fallback
        self._runner = None
        self.backend = "unloaded"

    def load(self):
        import torch
        from seedvr2_infer import InferenceConfig, Runner

        here = Path(__file__).resolve().parent
        models = here / "models"
        dit = models / MODEL_FILES[self.model_key]
        vae = models / "ema_vae_fp16.safetensors"
        device = "cuda:0" if torch.cuda.is_available() else "cpu"
        cfg = InferenceConfig(
            model_key=self.model_key, seed=self.seed, low_vram=self.low_vram,
            device=device, dtype=torch.float16 if device != "cpu" else torch.float32,
        )
        if self.low_vram:                    # block-swap / offload (spec §6.3.b)
            cfg.blocks_to_swap = 16
            cfg.dit_offload_device = "cpu"
        self._runner = Runner(dit, vae, cfg)
        self._runner.load(force_fallback=self.force_fallback)
        self.backend = self._runner.backend
        logmsg(f"SeedVR2 backend={self.backend} device={device} model={self.model_key}")
        if self.backend == "fallback":
            logmsg("vendored SeedVR2 not installed — bicubic fallback (run "
                   "fetch_vendor.py to enable the real model)", "warn")

    def restore_tiles(self, tiles, on_progress):
        return self._runner.restore_tiles(tiles, on_progress)


# ------------------------------------------------------------------ main run
def run(req: dict) -> None:
    t0 = time.time()
    src_path = req["input"]
    out_path = req["output"]
    target_mp = float(req.get("target_mp", 16.0))
    seed = int(req.get("seed", 369))
    grid = tuple(req.get("tile_grid", [3, 3]))
    overlap = float(req.get("overlap", 0.15))

    try:
        from PIL import ImageOps
        src = ImageOps.exif_transpose(Image.open(src_path)).convert("RGB")
        w, h = src.size

        scale = compute_scale(w, h, target_mp)
        cw, ch = round(w * scale), round(h * scale)
        logmsg(f"scale={scale:.3f} -> canvas {cw}x{ch}")
        canvas = lanczos(src, cw, ch)                      # step 2: pre-scale

        tiles = plan_tiles(cw, ch, grid, overlap)          # step 3: tiling
        model = SeedVR2Model(req.get("model", "7b_q4"),
                             bool(req.get("low_vram", False)), seed,
                             force_fallback=bool(req.get("force_fallback", False)))
        model.load()

        crops = [canvas.crop((t.x, t.y, t.x + t.w, t.y + t.h)) for t in tiles]
        restored = model.restore_tiles(              # step 4: 0.25x down → 4x → colour
            crops, on_progress=lambda done, total: progress("tile", done, total))

        result = reassemble(cw, ch, tiles, restored, feather=64)   # step 5

        # step 6: save + EXIF re-attach
        fmt = out_path.rsplit(".", 1)[-1].lower()
        params = {}
        try:
            import piexif
            exif = piexif.load(src_path)
            exif["0th"][piexif.ImageIFD.Software] = "Citrine Photo"
            params["exif"] = piexif.dump(exif)
        except Exception:
            pass
        if fmt in ("jpg", "jpeg"):
            result.save(out_path, "JPEG", quality=95, subsampling=0, **params)
        else:
            result.save(out_path, "PNG", **params)

        emit({"event": "done", "output": out_path, "width": result.width,
              "height": result.height, "elapsed_sec": round(time.time() - t0, 2)})

    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "out of memory" in msg.lower() or "CUDA out of memory" in msg:
            emit({"event": "error", "code": "OOM", "msg": "CUDA out of memory",
                  "hint": "try 3B model, lower target MP, or enable low-VRAM mode"})
        else:
            emit({"event": "error", "code": "ENGINE", "msg": msg})


def main() -> None:
    line = sys.stdin.readline().lstrip("﻿")  # tolerate a BOM on stdin
    if not line.strip():
        emit({"event": "error", "code": "NO_REQUEST", "msg": "empty stdin"})
        return
    run(json.loads(line))


if __name__ == "__main__":
    main()
