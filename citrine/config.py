"""Config load/save (data/config.json)."""
from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_CONFIG: dict[str, Any] = {
    "language": "zh-Hant",
    "output_dir": "",              # empty => paths.default_output_dir()
    "data_dir": "",                # empty => paths.default_data_dir()
    "output_format": "png",        # png | jpeg
    "jpeg_quality": 95,
    "keep_exif": True,
    "engine_mode": "auto",         # auto | fast | pro
    "target_mp": 16.0,
    "seed": 369,
    "seed_fixed": True,
    "open_output_after": True,
    # auto_model: pick 7B/3B by VRAM at startup until the user picks one explicitly
    "seedvr2": {"installed": False, "model": "7b_q4", "low_vram": False,
                "auto_model": True},
    "ncnn": {"model": "realesrgan-x4plus", "face_restore": False},
    # window geometry / last-used bits
    "window": {"geometry": ""},
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    """A dict-backed config with dotted-key access and atomic save."""

    def __init__(self, path: Path, data: dict | None = None):
        self._path = Path(path)
        self._data = _deep_merge(DEFAULT_CONFIG, data or {})

    @classmethod
    def load(cls, path: Path) -> "Config":
        path = Path(path)
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                return cls(path, raw)
            except Exception as e:  # corrupt config -> defaults, keep a backup
                log.warning("Config unreadable (%s); using defaults", e)
                try:
                    path.rename(path.with_suffix(".json.bad"))
                except Exception:
                    pass
        return cls(path)

    def get(self, key: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key: str, value: Any) -> None:
        parts = key.split(".")
        node = self._data
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value

    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        tmp.replace(self._path)

    @property
    def data(self) -> dict:
        return self._data
