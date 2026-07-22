"""QThread worker that runs an engine off the UI thread and marshals events."""
from __future__ import annotations

import logging

from PySide6.QtCore import QThread, Signal

from ..paths import Paths
from . import ncnn_engine
from .protocol import UpscaleRequest
from .seedvr2_engine import Seedvr2Process

log = logging.getLogger(__name__)


class EngineWorker(QThread):
    progress = Signal(float, str)     # percent, stage
    logline = Signal(str, str)        # msg, level
    done = Signal(dict)               # done event
    failed = Signal(dict)             # error event

    def __init__(self, req: UpscaleRequest, engine: str, paths: Paths, parent=None):
        super().__init__(parent)
        self.req = req
        self.engine = engine          # "fast" | "pro"
        self.paths = paths
        self._stop = False
        self._seedvr2: Seedvr2Process | None = None

    def cancel(self) -> None:
        self._stop = True
        if self._seedvr2:
            self._seedvr2.cancel()

    def _emit(self, ev: dict) -> None:
        kind = ev.get("event")
        if kind == "progress":
            self.progress.emit(float(ev.get("percent", 0.0)), ev.get("stage", ""))
        elif kind == "log":
            self.logline.emit(ev.get("msg", ""), ev.get("level", "info"))
        elif kind == "done":
            self.done.emit(ev)
        elif kind == "error":
            self.failed.emit(ev)

    def run(self) -> None:  # QThread entry
        try:
            if self.engine == "pro":
                self._seedvr2 = Seedvr2Process(
                    self.paths.seedvr2_python, self.paths.seedvr2_engine_py
                )
                self._seedvr2.run(self.req, self._emit)
            else:
                ncnn_engine.run_ncnn(
                    self.req,
                    exe=self.paths.realesrgan_exe,
                    models_dir=self.paths.realesrgan_dir / "models",
                    gfpgan_dir=self.paths.gfpgan_dir,
                    emit=self._emit,
                    stop=lambda: self._stop,
                )
        except Exception as e:  # noqa: BLE001
            log.exception("worker crashed")
            self.failed.emit({"event": "error", "code": "WORKER", "msg": str(e)})
