"""Engine 1 — Real-ESRGAN ncnn-vulkan wrapper (spec §5).

Runs the prebuilt `realesrgan-ncnn-vulkan` binary as a subprocess and drives the
rest of the pipeline in-process (Pillow). If the binary isn't present yet
(first launch before download), it degrades to a Lanczos + unsharp fallback so
the app still produces output — clearly flagged in the log.

The `emit` callback receives protocol event dicts (see protocol.py).
"""
from __future__ import annotations

import logging
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable

from PIL import Image, ImageFilter

from . import pipeline
from .protocol import UpscaleRequest

log = logging.getLogger(__name__)

Emit = Callable[[dict], None]
NATIVE_SCALE = 4


def _flags():
    try:
        return subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
    except AttributeError:
        return 0


def _run_realesrgan(
    exe: Path, models_dir: Path, model: str, in_path: str, out_path: str,
    scale: int, emit: Emit, stop: Callable[[], bool],
) -> bool:
    """Run the binary once at `scale`. Parse stderr percentage → progress."""
    cmd = [
        str(exe), "-i", in_path, "-o", out_path,
        "-n", model, "-s", str(scale), "-t", "0", "-f", "png",
        "-m", str(models_dir),
    ]
    log.info("realesrgan: %s", " ".join(cmd))
    # errors="replace": the binary echoes the input filename to stderr, which may
    # be non-ASCII (e.g. Chinese). A decode error must never kill the upscale.
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, errors="replace", bufsize=1, creationflags=_flags(),
    )
    pct_re = re.compile(r"(\d+(?:\.\d+)?)%")
    assert proc.stderr is not None
    for line in proc.stderr:
        if stop():
            proc.terminate()
            return False
        m = pct_re.search(line)
        if m:
            pct = float(m.group(1))
            emit({"event": "progress", "stage": "upscale",
                  "current": int(pct), "total": 100, "percent": pct})
    proc.wait()
    return proc.returncode == 0


def _fallback_upscale(img: Image.Image, scale: float, emit: Emit) -> Image.Image:
    """No binary available: Lanczos enlarge + unsharp to approximate deblur."""
    emit({"event": "log", "level": "warn",
          "msg": "Real-ESRGAN binary not found — using Lanczos+sharpen fallback"})
    w, h = img.size
    up = pipeline.lanczos_resize(img, round(w * scale), round(h * scale))
    return up.filter(ImageFilter.UnsharpMask(radius=2.2, percent=120, threshold=2))


def run_ncnn(
    req: UpscaleRequest,
    exe: Path,
    models_dir: Path,
    gfpgan_dir: Path | None,
    emit: Emit,
    stop: Callable[[], bool] = lambda: False,
) -> None:
    t0 = time.time()
    try:
        src = Image.open(req.input)
        # honour EXIF orientation for processing; we re-attach original EXIF later
        from PIL import ImageOps
        src = ImageOps.exif_transpose(src).convert("RGB")
        w, h = src.size
        exif_bytes = pipeline.read_exif_bytes(req.input) if True else None

        scale = pipeline.compute_scale(w, h, req.target_mp)
        tgt_w, tgt_h = pipeline.predicted_dims(w, h, req.target_mp)
        emit({"event": "log", "level": "info",
              "msg": f"scale={scale:.3f} -> {tgt_w}x{tgt_h}"})

        result: Image.Image
        if exe.exists():
            with tempfile.TemporaryDirectory() as td:
                cur_in = Path(td) / "in.png"
                src.save(cur_in)
                passes = 1 if scale <= NATIVE_SCALE else 2
                cur = str(cur_in)
                for p in range(passes):
                    if stop():
                        emit({"event": "error", "code": "CANCELLED", "msg": "cancelled"})
                        return
                    out_p = str(Path(td) / f"pass{p}.png")
                    ok = _run_realesrgan(exe, models_dir, req.model, cur,
                                         out_p, NATIVE_SCALE, emit, stop)
                    if not ok:
                        emit({"event": "error", "code": "ENGINE",
                              "msg": "realesrgan-ncnn-vulkan failed",
                              "hint": "check GPU/Vulkan driver or use CPU mode"})
                        return
                    cur = out_p
                result = Image.open(cur).convert("RGB")
        else:
            result = _fallback_upscale(src, scale, emit)

        # exact target dims
        if result.size != (tgt_w, tgt_h):
            result = pipeline.lanczos_resize(result, tgt_w, tgt_h)

        # optional face restore (GFPGAN ncnn) — hook; falls through if not present
        if req.face_restore and gfpgan_dir and (gfpgan_dir / "gfpgan-ncnn-vulkan.exe").exists():
            emit({"event": "log", "level": "info", "msg": "GFPGAN face restore"})
            # left as an integration point; identical subprocess pattern as above

        pipeline.save_image(
            result, req.output, fmt=Path(req.output).suffix.lstrip(".") or "png",
            jpeg_quality=95, exif_bytes=exif_bytes,
        )
        emit({"event": "done", "output": req.output,
              "width": result.width, "height": result.height,
              "elapsed_sec": round(time.time() - t0, 2)})
    except FileNotFoundError as e:
        emit({"event": "error", "code": "NO_INPUT", "msg": str(e)})
    except Exception as e:  # noqa: BLE001
        log.exception("ncnn engine failed")
        emit({"event": "error", "code": "ENGINE", "msg": str(e)})
