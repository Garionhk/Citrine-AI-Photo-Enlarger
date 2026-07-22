"""SeedVR2 inference adapter — the Phase-0 vendoring seam (spec §6.3, §10).

This is the ONE place the vendored SeedVR2 code plugs in. Everything portable
lives here concretely:

  * weight paths     — DiT GGUF + VAE safetensors (installer downloads them)
  * tensor plumbing  — PIL <-> torch, device/dtype, 0.25x down -> 4x up
  * colour correction— wavelet (spec default), on-device
  * VRAM hygiene     — empty_cache + gc between tiles; block-swap flag for low VRAM

The model-specific call is isolated behind `VendorBinding`. The primary binding
(`NumzCliBinding`) drives numz/ComfyUI-SeedVR2_VideoUpscaler's **standalone
`inference_cli.py`** as a subprocess over a directory of tiles — a single model
load for the whole image, built on the repo's *public CLI* rather than its
ComfyUI-coupled internals (the spec §6.3 "extract core inference / standalone"
path). Arg names + model tokens below are verified against the repo:
  input dir (positional), --output, --model_dir, --dit_model <exact filename>,
  --resolution, --batch_size, --seed, --color_correction, --cuda_device,
  --blocks_to_swap, --dit_offload_device, --cache_dit, --cache_vae.

If no vendored code is present, a clearly-labelled on-GPU FallbackBinding keeps
the pipeline runnable (bicubic 4x + unsharp) and logs `backend=fallback`.

VERIFIED WORKING against numz commit 4490bd1 on an RTX A4000 (16 GB): the full
4-phase pipeline (VAE encode → DiT upscale → VAE decode → post) runs the 7B
Q4_K_M model end-to-end. inference_cli.py writes each output with the SAME
filename as its input into --output, so the sorted-order mapping below is exact.
The CLI also needs the repo's configs_{3b,7b}/ and pos_emb.pt/neg_emb.pt (copied
by the vendor step) and its package dir on PYTHONPATH (set when spawning).
"""
from __future__ import annotations

import gc
import importlib
import logging
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

from color_fix import apply_color_correction

log = logging.getLogger(__name__)

# exact registry filenames (verified against src/utils/model_registry.py)
DIT_FILES = {
    "7b_q4": "seedvr2_ema_7b-Q4_K_M.gguf",
    "3b_q4": "seedvr2_ema_3b-Q4_K_M.gguf",
}


class VendorUnavailable(RuntimeError):
    """Raised by a binding when its vendored package/weights aren't present."""


@dataclass
class InferenceConfig:
    model_key: str = "7b_q4"          # 7b_q4 | 3b_q4
    resolution: int = 1024            # workflow value (short side)
    seed: int = 369
    color_correction: str = "wavelet"
    low_vram: bool = False
    blocks_to_swap: int = 0           # set when low_vram (block-swap)
    dit_offload_device: str = "none"  # "cpu" when low_vram
    cuda_device: str = "0"
    device: str = "cuda:0"
    dtype: torch.dtype = field(default_factory=lambda: torch.float16)


# ----------------------------------------------------------------- tensor utils
def pil_to_bchw(img: Image.Image, device: str, dtype: torch.dtype) -> torch.Tensor:
    arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    return torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device=device, dtype=dtype)


def bchw_to_pil(t: torch.Tensor) -> Image.Image:
    t = t.clamp(0, 1).float().squeeze(0).permute(1, 2, 0).cpu().numpy()
    return Image.fromarray((t * 255.0 + 0.5).astype(np.uint8), "RGB")


# ----------------------------------------------------------------- bindings
class VendorBinding:
    """Adapter to a specific vendored SeedVR2 codebase."""

    name = "abstract"

    def load(self, dit_path: Path, vae_path: Path, cfg: InferenceConfig) -> None:
        raise NotImplementedError

    def upscale4x(self, smalls: list[torch.Tensor], cfg: InferenceConfig) -> list[torch.Tensor]:
        """Restore each small (1,3,h,w in [0,1]) to ~(1,3,4h,4w). One model load."""
        raise NotImplementedError

    def unload(self) -> None:
        pass


class NumzCliBinding(VendorBinding):
    """Drives numz inference_cli.py over a directory of tiles (verified flags)."""

    name = "numz"
    PACKAGE = "vendor.seedvr2_numz"

    def __init__(self):
        self._cli: Path | None = None
        self._model_dir: Path | None = None
        self._dit_model: str | None = None

    @classmethod
    def available(cls) -> bool:
        try:
            pkg = importlib.import_module(cls.PACKAGE)
        except Exception:
            return False
        root = Path(pkg.__file__).parent
        return (root / "inference_cli.py").exists()

    def load(self, dit_path, vae_path, cfg):
        pkg = importlib.import_module(self.PACKAGE)
        self._cli = Path(pkg.__file__).parent / "inference_cli.py"
        if not self._cli.exists():
            raise VendorUnavailable("inference_cli.py missing in vendored package")
        self._model_dir = Path(dit_path).parent
        self._dit_model = DIT_FILES.get(cfg.model_key, Path(dit_path).name)

    def upscale4x(self, smalls, cfg):
        assert self._cli and self._model_dir
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "in"
            out_dir = Path(td) / "out"
            in_dir.mkdir(); out_dir.mkdir()
            names = []
            min_short = 10 ** 9
            for i, s in enumerate(smalls):
                name = f"tile_{i:04d}.png"
                bchw_to_pil(s).save(in_dir / name)
                names.append(name)
                min_short = min(min_short, s.shape[-2], s.shape[-1])
            resolution = int(round(4 * min_short))   # ~4x; engine fixes exact size

            cmd = [
                sys.executable, str(self._cli), str(in_dir),
                "--output", str(out_dir),
                "--model_dir", str(self._model_dir),
                "--dit_model", str(self._dit_model),
                "--resolution", str(resolution),
                "--batch_size", "1",
                "--seed", str(cfg.seed),
                "--color_correction", "none",   # engine does wavelet vs original tile
                "--cuda_device", cfg.cuda_device,
                "--attention_mode", "sdpa",     # spec §6.3.b
                "--output_format", "png",
                "--cache_dit", "--cache_vae",
            ]
            if cfg.low_vram:
                cmd += ["--blocks_to_swap", str(cfg.blocks_to_swap or 16),
                        "--dit_offload_device", "cpu", "--vae_offload_device", "cpu"]

            # the embedded Python doesn't put the script dir on sys.path, so the
            # CLI's `import src` needs the package dir on PYTHONPATH.
            pkg_dir = str(self._cli.parent)
            env = os.environ.copy()
            env["PYTHONPATH"] = pkg_dir + os.pathsep + env.get("PYTHONPATH", "")
            # The CLI prints emoji. With stdout captured (not a tty) Windows
            # defaults the child to cp1252, which raises UnicodeEncodeError and
            # kills it. Force UTF-8 rather than relying on the parent's env.
            env["PYTHONUTF8"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            log.info("numz CLI: %s", " ".join(cmd))
            proc = subprocess.run(cmd, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace",
                                  cwd=pkg_dir, env=env)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"inference_cli failed (exit {proc.returncode}): "
                    f"{proc.stderr[-800:]}")

            # inference_cli writes each output with the same filename as its
            # input; we named inputs tile_0000.png… so sorted order == input order.
            outs = sorted(out_dir.glob("*.png"))
            if len(outs) != len(smalls):
                raise RuntimeError(
                    f"expected {len(smalls)} outputs, got {len(outs)} "
                    f"(check inference_cli output naming)")
            results = []
            for p in outs:
                results.append(pil_to_bchw(Image.open(p), cfg.device, cfg.dtype))
            return results


class ByteDanceBinding(VendorBinding):
    """ByteDance-Seed/SeedVR official fallback (spec §6.3).

    The official repo exposes `projects/inference_seedvr2_*.py` scripts; wire the
    same subprocess pattern as NumzCliBinding once vendored. Left unimplemented
    so the resolver skips to fallback rather than pretending.
    """

    name = "bytedance"
    PACKAGE = "vendor.seedvr_bytedance"

    @classmethod
    def available(cls) -> bool:
        try:
            importlib.import_module(cls.PACKAGE)
            return True
        except Exception:
            return False

    def load(self, dit_path, vae_path, cfg):
        raise VendorUnavailable("ByteDance binding not wired — vendor numz instead")

    def upscale4x(self, smalls, cfg):
        raise VendorUnavailable("ByteDance binding not wired")


class FallbackBinding(VendorBinding):
    """No vendored model — honest, GPU-backed 4x placeholder (bicubic + unsharp).

    NOT SeedVR2 quality; keeps the tiling/colour/plumbing exercisable until the
    vendored code lands.
    """

    name = "fallback"

    def load(self, dit_path, vae_path, cfg):
        pass

    def upscale4x(self, smalls, cfg):
        out = []
        for s in smalls:
            up = F.interpolate(s, scale_factor=4, mode="bicubic",
                               align_corners=False).clamp(0, 1)
            blur = F.avg_pool2d(F.pad(up, (1, 1, 1, 1), mode="replicate"), 3, 1)
            out.append((up + 0.6 * (up - blur)).clamp(0, 1))
        return out


def resolve_binding(prefer: str | None = None) -> VendorBinding:
    """numz → bytedance → fallback (spec §6.3), unless `prefer` forces one."""
    if prefer != "fallback":
        if (prefer in (None, "numz")) and NumzCliBinding.available():
            log.info("SeedVR2 binding: numz (inference_cli.py)")
            return NumzCliBinding()
        if (prefer in (None, "bytedance")) and ByteDanceBinding.available():
            log.info("SeedVR2 binding: bytedance")
            return ByteDanceBinding()
    log.warning("SeedVR2: no vendored inference found — using fallback")
    return FallbackBinding()


# ----------------------------------------------------------------- runner
ProgressCb = Callable[[int, int], None]


class Runner:
    """Loads models once, restores tiles. Used by engine.py's SeedVR2Model."""

    def __init__(self, dit_path: str | Path, vae_path: str | Path, cfg: InferenceConfig):
        self.dit_path = Path(dit_path)
        self.vae_path = Path(vae_path)
        self.cfg = cfg
        self._binding: VendorBinding | None = None

    @property
    def backend(self) -> str:
        return self._binding.name if self._binding else "unloaded"

    def load(self, force_fallback: bool = False) -> None:
        prefer = "fallback" if (force_fallback or not self.dit_path.exists()) else None
        self._binding = resolve_binding(prefer)
        self._binding.load(self.dit_path, self.vae_path, self.cfg)

    def restore_tiles(self, tiles: list[Image.Image],
                      on_progress: ProgressCb | None = None) -> list[Image.Image]:
        """Batch: 0.25x down → model 4x → exact size → wavelet colour-match (§6.3.4)."""
        assert self._binding is not None, "call load() first"
        cfg = self.cfg
        fulls = [pil_to_bchw(t, cfg.device, cfg.dtype) for t in tiles]
        smalls = [F.interpolate(f, scale_factor=0.25, mode="bicubic",
                                align_corners=False).clamp(0, 1) for f in fulls]

        with torch.no_grad():
            ups = self._binding.upscale4x(smalls, cfg)          # one model load

        results: list[Image.Image] = []
        for i, (up, full, tile) in enumerate(zip(ups, fulls, tiles)):
            w, h = tile.size
            if up.shape[-2:] != (h, w):                          # step 4c
                up = F.interpolate(up, size=(h, w), mode="bicubic",
                                   align_corners=False).clamp(0, 1)
            up = apply_color_correction(up, full, cfg.color_correction)
            results.append(bchw_to_pil(up))
            del up
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            gc.collect()
            if on_progress:
                on_progress(i + 1, len(tiles))
        del fulls, smalls, ups
        return results

    def restore(self, tile: Image.Image, seed: int | None = None) -> Image.Image:
        """Single-tile convenience (used in tests / small inputs)."""
        if seed is not None:
            self.cfg.seed = seed
        return self.restore_tiles([tile])[0]

    def unload(self) -> None:
        if self._binding:
            self._binding.unload()
        self._binding = None
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        gc.collect()
