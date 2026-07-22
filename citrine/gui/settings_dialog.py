"""Settings dialog: language, folders, engine management, log viewer."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from .. import i18n
from ..config import Config
from ..gpu import GpuInfo
from ..paths import Paths
from .widgets import PrimaryButton


def _dir_size_str(path: Path) -> str:
    if not path.exists():
        return "0 MB"
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    gb = total / (1024 ** 3)
    return f"{gb:.1f} GB" if gb >= 1 else f"{total / (1024**2):.0f} MB"


class SettingsDialog(QDialog):
    def __init__(self, config: Config, paths: Paths, gpu: GpuInfo, parent=None):
        super().__init__(parent)
        self.config = config
        self.paths = paths
        self.gpu = gpu
        self.setWindowTitle(i18n.tr("settings.title"))
        self.setMinimumWidth(520)
        self._build()

    def _build(self):
        v = QVBoxLayout(self)
        v.setSpacing(14)

        # --- general ---
        gen = QGroupBox(i18n.tr("settings.title"))
        form = QFormLayout(gen)
        form.setSpacing(10)

        self.lang = QComboBox()
        self.lang.addItem("繁體中文", "zh-Hant")
        self.lang.addItem("English", "en")
        idx = self.lang.findData(self.config.get("language"))
        self.lang.setCurrentIndex(max(0, idx))
        form.addRow(i18n.tr("settings.language"), self.lang)

        self.data_dir = self._path_row(str(self.paths.data_dir))
        form.addRow(i18n.tr("settings.data_dir"), self.data_dir["row"])

        out = self.config.get("output_dir") or str(self.paths.default_output_dir())
        self.out_dir = self._path_row(out)
        form.addRow(i18n.tr("settings.output_dir"), self.out_dir["row"])

        self.open_after = QCheckBox(i18n.tr("settings.open_after"))
        self.open_after.setChecked(bool(self.config.get("open_output_after")))
        form.addRow("", self.open_after)
        v.addWidget(gen)

        # --- engine management ---
        eng = QGroupBox(i18n.tr("settings.engine_mgmt"))
        ev = QVBoxLayout(eng)
        installed = bool(self.config.get("seedvr2.installed"))
        size = _dir_size_str(self.paths.seedvr2_dir)
        status = (i18n.tr("settings.installed", size=size) if installed
                  else i18n.tr("settings.not_installed"))
        self.seedvr2_status = QLabel(f"SeedVR2 — {status}")
        ev.addWidget(self.seedvr2_status)

        if not self.gpu.has_nvidia:
            note = QLabel(i18n.tr("engine.pro.unavailable"))
            note.setObjectName("Muted")
            note.setWordWrap(True)
            ev.addWidget(note)

        btn_row = QHBoxLayout()
        self.btn_install = QPushButton(
            i18n.tr("settings.uninstall_seedvr2") if installed
            else i18n.tr("settings.install_seedvr2")
        )
        self.btn_install.setEnabled(self.gpu.has_nvidia)
        self.btn_install.clicked.connect(self._on_engine_button)
        btn_row.addWidget(self.btn_install)
        btn_row.addStretch(1)
        ev.addLayout(btn_row)
        v.addWidget(eng)

        # --- log viewer ---
        log_row = QHBoxLayout()
        self.btn_log = QPushButton(i18n.tr("settings.view_log"))
        self.btn_log.clicked.connect(self._open_log)
        log_row.addWidget(self.btn_log)
        log_row.addStretch(1)
        v.addLayout(log_row)

        # --- footer ---
        foot = QHBoxLayout()
        foot.addStretch(1)
        cancel = QPushButton(i18n.tr("settings.cancel"))
        cancel.clicked.connect(self.reject)
        save = PrimaryButton(i18n.tr("settings.save"))
        save.clicked.connect(self._save)
        foot.addWidget(cancel)
        foot.addWidget(save)
        v.addLayout(foot)

    def _path_row(self, initial: str) -> dict:
        from PySide6.QtWidgets import QWidget
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        edit = QLineEdit(initial)
        browse = QPushButton(i18n.tr("settings.browse"))
        browse.clicked.connect(lambda: self._browse_into(edit))
        h.addWidget(edit, 1)
        h.addWidget(browse)
        return {"row": w, "edit": edit}

    def _browse_into(self, edit: QLineEdit):
        d = QFileDialog.getExistingDirectory(self, i18n.tr("settings.browse"),
                                             edit.text())
        if d:
            edit.setText(d)

    def _on_engine_button(self):
        from PySide6.QtWidgets import QMessageBox
        from ..installer import fmt_bytes, uninstall_seedvr2

        if bool(self.config.get("seedvr2.installed")):
            size = _dir_size_str(self.paths.seedvr2_dir)
            if QMessageBox.question(
                self, i18n.tr("settings.uninstall_seedvr2"),
                i18n.tr("wizard.confirm_uninstall", size=size),
            ) != QMessageBox.Yes:
                return
            freed = uninstall_seedvr2(self.config, self.paths)
            QMessageBox.information(
                self, "SeedVR2",
                i18n.tr("wizard.uninstalled", size=fmt_bytes(freed)))
            self._refresh_engine_state()
            return

        from .install_wizard import InstallWizard
        wiz = InstallWizard(self.config, self.paths, self.gpu, self)
        if wiz.exec() and wiz.success:
            self._refresh_engine_state()

    def _refresh_engine_state(self):
        installed = bool(self.config.get("seedvr2.installed"))
        size = _dir_size_str(self.paths.seedvr2_dir)
        status = (i18n.tr("settings.installed", size=size) if installed
                  else i18n.tr("settings.not_installed"))
        self.seedvr2_status.setText(f"SeedVR2 — {status}")
        self.btn_install.setText(
            i18n.tr("settings.uninstall_seedvr2") if installed
            else i18n.tr("settings.install_seedvr2"))

    def _open_log(self):
        log_file = self.paths.logs_dir / "citrine.log"
        try:
            if sys.platform == "win32":
                os.startfile(str(log_file))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(log_file)])
        except Exception:
            pass

    def _save(self):
        self.config.set("language", self.lang.currentData())
        self.config.set("output_dir", self.out_dir["edit"].text().strip())
        self.config.set("data_dir", self.data_dir["edit"].text().strip())
        self.config.set("open_output_after", self.open_after.isChecked())
        self.config.save()
        self.accept()
