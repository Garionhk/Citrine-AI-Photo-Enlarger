"""Engine 2 — SeedVR2 Pro (spec §6), GUI-side launcher.

The heavy work runs in the *separate embedded Python* (never in this exe). This
module just spawns `engines/seedvr2/python/python.exe engine.py`, writes the
request as one JSON line to stdin, and relays JSON-line events from stdout.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
from pathlib import Path
from typing import Callable

from .protocol import UpscaleRequest, parse_event

log = logging.getLogger(__name__)
Emit = Callable[[dict], None]


def _flags():
    try:
        return subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
    except AttributeError:
        return 0


def _utf8_env() -> dict:
    """Child Python must use UTF-8: its stdout is a pipe, so Windows would
    otherwise default to cp1252 and crash on non-ASCII output (the vendored
    SeedVR2 CLI prints emoji)."""
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


class Seedvr2Process:
    """Manages one engine subprocess so the GUI can cancel it cleanly."""

    def __init__(self, python_exe: Path, engine_py: Path):
        self.python_exe = Path(python_exe)
        self.engine_py = Path(engine_py)
        self._proc: subprocess.Popen | None = None
        self._cancel = threading.Event()

    def available(self) -> bool:
        return self.python_exe.exists() and self.engine_py.exists()

    def cancel(self) -> None:
        self._cancel.set()
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def run(self, req: UpscaleRequest, emit: Emit) -> None:
        if not self.available():
            emit({"event": "error", "code": "NOT_INSTALLED",
                  "msg": "SeedVR2 is not installed",
                  "hint": "Install it in Settings → Engine management"})
            return
        try:
            self._proc = subprocess.Popen(
                [str(self.python_exe), str(self.engine_py)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, bufsize=1,
                encoding="utf-8", errors="replace",
                cwd=str(self.engine_py.parent), env=_utf8_env(),
                creationflags=_flags(),
            )
        except Exception as e:  # noqa: BLE001
            emit({"event": "error", "code": "SPAWN", "msg": str(e)})
            return

        assert self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(req.to_json() + "\n")
        self._proc.stdin.flush()

        for line in self._proc.stdout:
            if self._cancel.is_set():
                break
            ev = parse_event(line)
            if ev:
                emit(ev)

        rc = self._proc.wait()
        if rc != 0 and not self._cancel.is_set():
            stderr = (self._proc.stderr.read() if self._proc.stderr else "")[-2000:]
            emit({"event": "error", "code": "CRASH",
                  "msg": f"engine exited with code {rc}", "hint": stderr})
