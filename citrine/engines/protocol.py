"""Shared engine subprocess protocol (JSON lines over stdin/stdout).

Both engines look identical to the GUI. See spec §4.

Request (one line, stdin):
    {"cmd":"upscale","input":"...","output":"...","target_mp":16.0,
     "seed":369,"tile_grid":[3,3],"overlap":0.15,"face_restore":false,"model":"7b_q4"}

Events (stdout, one JSON per line):
    {"event":"progress","stage":"tile","current":4,"total":9,"percent":44.4}
    {"event":"log","level":"info","msg":"..."}
    {"event":"done","output":"...","width":4896,"height":3264,"elapsed_sec":83.2}
    {"event":"error","code":"OOM","msg":"CUDA out of memory","hint":"..."}
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class UpscaleRequest:
    cmd: str = "upscale"
    input: str = ""
    output: str = ""
    target_mp: float = 16.0
    seed: int = 369
    tile_grid: tuple[int, int] = (3, 3)
    overlap: float = 0.15
    face_restore: bool = False
    model: str = "7b_q4"

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, line: str) -> "UpscaleRequest":
        d = json.loads(line)
        d.pop("cmd", None)
        if "tile_grid" in d and isinstance(d["tile_grid"], list):
            d["tile_grid"] = tuple(d["tile_grid"])
        return cls(**d)


# --- event helpers (used by engine-side code writing to stdout) ---------------

def event_progress(stage: str, current: int, total: int) -> str:
    pct = round(100.0 * current / total, 1) if total else 0.0
    return json.dumps(
        {"event": "progress", "stage": stage, "current": current,
         "total": total, "percent": pct}
    )


def event_log(msg: str, level: str = "info") -> str:
    return json.dumps({"event": "log", "level": level, "msg": msg})


def event_done(output: str, width: int, height: int, elapsed_sec: float) -> str:
    return json.dumps(
        {"event": "done", "output": output, "width": width,
         "height": height, "elapsed_sec": round(elapsed_sec, 2)}
    )


def event_error(code: str, msg: str, hint: str = "") -> str:
    return json.dumps({"event": "error", "code": code, "msg": msg, "hint": hint})


def parse_event(line: str) -> dict[str, Any] | None:
    line = line.strip()
    if not line:
        return None
    try:
        obj = json.loads(line)
        if isinstance(obj, dict) and "event" in obj:
            return obj
    except json.JSONDecodeError:
        return None
    return None
