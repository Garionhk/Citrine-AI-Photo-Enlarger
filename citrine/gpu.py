"""GPU / compatibility detection for the Pro (SeedVR2) engine gate."""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
from dataclasses import dataclass

log = logging.getLogger(__name__)

# CUDA 12.8 first shipped with driver >= 570.xx (Windows). Approximate gate.
MIN_DRIVER_FOR_CU128 = 570.0


@dataclass
class GpuInfo:
    name: str = ""
    vram_mb: int = 0
    driver: str = ""
    has_nvidia: bool = False
    cuda128_ok: bool = False

    @property
    def vram_gb(self) -> float:
        return round(self.vram_mb / 1024, 1)

    def recommended_model(self) -> str | None:
        """7b_q4 for >=12GB, 3b for 6-10GB, else None."""
        if not self.has_nvidia:
            return None
        if self.vram_gb >= 12:
            return "7b_q4"
        if self.vram_gb >= 6:
            return "3b_q4"
        return None


def _no_creation_flags():
    # Avoid flashing a console window on Windows when frozen.
    try:
        return subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
    except AttributeError:
        return 0


def detect_gpu() -> GpuInfo:
    info = GpuInfo()
    if not shutil.which("nvidia-smi"):
        log.info("nvidia-smi not found; no NVIDIA GPU")
        return info
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            errors="replace",   # never lose GPU detection to a decode error
            timeout=10,
            creationflags=_no_creation_flags(),
        )
    except Exception as e:
        log.warning("nvidia-smi failed: %s", e)
        return info

    line = out.strip().splitlines()[0] if out.strip() else ""
    parts = [p.strip() for p in line.split(",")]
    if len(parts) >= 3:
        info.name = parts[0]
        try:
            info.vram_mb = int(float(parts[1]))
        except ValueError:
            info.vram_mb = 0
        info.driver = parts[2]
        info.has_nvidia = True
        m = re.match(r"(\d+(?:\.\d+)?)", info.driver)
        if m:
            info.cuda128_ok = float(m.group(1)) >= MIN_DRIVER_FOR_CU128
        log.info(
            "GPU: %s | %sMB | driver %s | cu128=%s",
            info.name, info.vram_mb, info.driver, info.cuda128_ok,
        )
    return info
