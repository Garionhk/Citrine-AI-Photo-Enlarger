"""SeedVR2 install wizard dialog (spec §6.2, Phase 4)."""
from __future__ import annotations

import shutil

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QVBoxLayout,
)

from .. import i18n
from ..config import Config
from ..gpu import GpuInfo
from ..installer import (
    Seedvr2Installer, fmt_bytes, load_manifest, required_bytes,
)
from ..paths import Paths
from ..theme import Palette
from .widgets import PrimaryButton, muted, section_title


class InstallWizard(QDialog):
    def __init__(self, config: Config, paths: Paths, gpu: GpuInfo, parent=None):
        super().__init__(parent)
        self.config = config
        self.paths = paths
        self.gpu = gpu
        self.installer: Seedvr2Installer | None = None
        self.success = False
        self._running = False
        try:
            self._manifest = load_manifest()
        except Exception:
            self._manifest = {}

        self.setWindowTitle(i18n.tr("wizard.title"))
        self.setMinimumWidth(560)
        self._build()
        self._update_disk()

    def _build(self):
        v = QVBoxLayout(self)
        v.setSpacing(12)
        v.addWidget(section_title(i18n.tr("wizard.title")))

        intro = QLabel(i18n.tr("wizard.intro"))
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        v.addWidget(intro)

        # model selector
        mrow = QHBoxLayout()
        mrow.addWidget(QLabel(i18n.tr("wizard.model")))
        self.model = QComboBox()
        rec = self.gpu.recommended_model() or "3b_q4"
        for key, label in (("7b_q4", "7B (Q4_K_M)"), ("3b_q4", "3B (Q4_K_M)")):
            suffix = i18n.tr("wizard.model.rec") if key == rec else ""
            self.model.addItem(label + suffix, key)
        idx = self.model.findData(rec)
        self.model.setCurrentIndex(max(0, idx))
        self.model.currentIndexChanged.connect(self._update_disk)
        mrow.addWidget(self.model, 1)
        v.addLayout(mrow)

        # disk info
        self.disk_req = muted("")
        self.disk_avail = muted("")
        v.addWidget(self.disk_req)
        v.addWidget(self.disk_avail)

        # progress (hidden until start)
        self.step_lbl = QLabel("")
        self.step_lbl.setStyleSheet(f"color: {Palette.ORANGE}; font-weight: 600;")
        self.step_lbl.setVisible(False)
        v.addWidget(self.step_lbl)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setVisible(False)
        v.addWidget(self.bar)

        self.speed_lbl = muted("")
        self.speed_lbl.setVisible(False)
        v.addWidget(self.speed_lbl)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setVisible(False)
        self.log.setMaximumBlockCount(400)
        self.log.setFixedHeight(150)
        f = QFont("Consolas"); f.setPointSize(9)
        self.log.setFont(f)
        v.addWidget(self.log)

        # footer
        foot = QHBoxLayout()
        foot.addStretch(1)
        self.btn_cancel = QPushButton(i18n.tr("wizard.cancel"))
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_start = PrimaryButton(i18n.tr("wizard.start"))
        self.btn_start.clicked.connect(self._start)
        foot.addWidget(self.btn_cancel)
        foot.addWidget(self.btn_start)
        v.addLayout(foot)

    # ------------------------------------------------------------------ disk
    def _avail_bytes(self) -> int:
        try:
            return shutil.disk_usage(str(self.paths.data_dir)).free
        except Exception:
            return 0

    def _req_bytes(self) -> int:
        if not self._manifest:
            return 9_000_000_000
        return required_bytes(self._manifest, self.model.currentData())

    def _update_disk(self):
        self.disk_req.setText(
            i18n.tr("wizard.disk_required", size=fmt_bytes(self._req_bytes())))
        self.disk_avail.setText(
            i18n.tr("wizard.disk_available", size=fmt_bytes(self._avail_bytes())))

    # ------------------------------------------------------------------ run
    def _start(self):
        if self._avail_bytes() < self._req_bytes():
            QMessageBox.warning(self, i18n.tr("wizard.title"),
                                i18n.tr("wizard.insufficient_disk"))
            return
        self._running = True
        self.model.setEnabled(False)
        self.btn_start.setEnabled(False)
        for w in (self.step_lbl, self.bar, self.speed_lbl, self.log):
            w.setVisible(True)

        self.installer = Seedvr2Installer(self.config, self.paths,
                                          self.model.currentData(), self)
        self.installer.step_changed.connect(self._on_step)
        self.installer.file_progress.connect(self._on_progress)
        self.installer.busy.connect(self._on_busy)
        self.installer.logline.connect(self._on_log)
        self.installer.finished_ok.connect(self._on_ok)
        self.installer.failed.connect(self._on_failed)
        self.installer.start()

    def _on_step(self, n: int, total: int, name: str):
        self.step_lbl.setText(i18n.tr("wizard.step", n=n, total=total, name=name))
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.speed_lbl.setText("")

    def _on_progress(self, pct: float, detail: str):
        if self.bar.maximum() == 0:  # leave busy state
            self.bar.setRange(0, 100)
        self.bar.setValue(int(pct))
        self.speed_lbl.setText(detail)

    def _on_busy(self, busy: bool):
        self.bar.setRange(0, 0) if busy else self.bar.setRange(0, 100)

    def _on_log(self, line: str):
        self.log.appendPlainText(line)

    def _on_ok(self):
        self._running = False
        self.success = True
        self.bar.setRange(0, 100); self.bar.setValue(100)
        self.step_lbl.setText(i18n.tr("wizard.done"))
        self._to_close_button()

    def _on_failed(self, msg: str):
        self._running = False
        self.step_lbl.setStyleSheet(f"color: {Palette.ERROR}; font-weight: 600;")
        self.step_lbl.setText(i18n.tr("wizard.failed", msg=msg))
        self.bar.setRange(0, 100); self.bar.setValue(0)
        self.model.setEnabled(True)
        self.btn_start.setEnabled(True)
        self.btn_start.setText(i18n.tr("wizard.start"))  # allow retry

    def _to_close_button(self):
        self.btn_start.setVisible(False)
        self.btn_cancel.setText(i18n.tr("wizard.close"))
        self.btn_cancel.clicked.disconnect()
        self.btn_cancel.clicked.connect(self.accept)

    # ------------------------------------------------------------------ close
    def reject(self):
        if self._running and self.installer:
            self.installer.cancel()
            self.installer.wait(4000)
        super().reject()

    def closeEvent(self, e):
        if self._running and self.installer:
            self.installer.cancel()
            self.installer.wait(4000)
        super().closeEvent(e)
