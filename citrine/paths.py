"""Runtime path resolution.

Data folder default: alongside the exe if writable, else %LOCALAPPDATA%\\CitrinePhoto.
Location is changeable in Settings (persisted in config.json).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _is_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except Exception:
        return False


def app_dir() -> Path:
    """Directory of the running exe (frozen) or the project root (dev)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """Base dir for bundled resources (citrine/resources).

    Under PyInstaller onefile, datas are unpacked to sys._MEIPASS; in dev they
    live next to this module.
    """
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", app_dir())) / "citrine" / "resources"
    return Path(__file__).resolve().parent / "resources"


def resource(*parts: str) -> Path:
    return resource_dir().joinpath(*parts)


def default_data_dir() -> Path:
    """Preferred data dir next to exe; fall back to LOCALAPPDATA."""
    beside = app_dir() / "data"
    if _is_writable(beside):
        return beside
    local = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "CitrinePhoto"
    local.mkdir(parents=True, exist_ok=True)
    return local


class Paths:
    """Resolved runtime paths, rooted at a data dir."""

    def __init__(self, data_dir: Path | None = None):
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)

    @property
    def config_file(self) -> Path:
        return self.data_dir / "config.json"

    @property
    def logs_dir(self) -> Path:
        p = self.data_dir / "logs"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def engines_dir(self) -> Path:
        p = self.data_dir / "engines"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def realesrgan_dir(self) -> Path:
        return self.engines_dir / "realesrgan"

    @property
    def realesrgan_exe(self) -> Path:
        return self.realesrgan_dir / "realesrgan-ncnn-vulkan.exe"

    @property
    def gfpgan_dir(self) -> Path:
        return self.engines_dir / "gfpgan"

    @property
    def seedvr2_dir(self) -> Path:
        return self.engines_dir / "seedvr2"

    @property
    def seedvr2_python(self) -> Path:
        return self.seedvr2_dir / "python" / "python.exe"

    @property
    def seedvr2_engine_py(self) -> Path:
        return self.seedvr2_dir / "engine.py"

    def default_output_dir(self) -> Path:
        p = self.data_dir / "output"
        p.mkdir(parents=True, exist_ok=True)
        return p
