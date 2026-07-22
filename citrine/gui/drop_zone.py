"""Drag-and-drop zone for images / folders (batch)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
)

from .. import i18n
from ..theme import Palette

SUPPORTED = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".heic", ".heif"}


def _collect(paths: list[str]) -> list[str]:
    out: list[str] = []
    for p in paths:
        pp = Path(p)
        if pp.is_dir():
            for f in sorted(pp.rglob("*")):
                if f.suffix.lower() in SUPPORTED:
                    out.append(str(f))
        elif pp.suffix.lower() in SUPPORTED:
            out.append(str(pp))
    return out


class DropZone(QFrame):
    files_added = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(190)
        self._apply_style(False)

        v = QVBoxLayout(self)
        v.setAlignment(Qt.AlignCenter)
        v.setSpacing(6)

        self.icon = QLabel("⬆")
        self.icon.setAlignment(Qt.AlignCenter)
        self.icon.setStyleSheet(f"font-size: 34px; color: {Palette.ORANGE};")
        self.hint = QLabel()
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.sub = QLabel()
        self.sub.setAlignment(Qt.AlignCenter)
        self.sub.setObjectName("Muted")
        self.fmt = QLabel()
        self.fmt.setAlignment(Qt.AlignCenter)
        self.fmt.setObjectName("Subtle")

        btns = QHBoxLayout()
        btns.setAlignment(Qt.AlignCenter)
        self.browse = QPushButton()
        self.browse.setCursor(Qt.PointingHandCursor)
        self.browse.clicked.connect(self._pick_files)
        self.browse_dir = QPushButton()
        self.browse_dir.setCursor(Qt.PointingHandCursor)
        self.browse_dir.clicked.connect(self._pick_folder)
        btns.addWidget(self.browse)
        btns.addWidget(self.browse_dir)

        v.addWidget(self.icon)
        v.addWidget(self.hint)
        v.addWidget(self.sub)
        v.addWidget(self.fmt)
        v.addSpacing(6)
        v.addLayout(btns)
        self.retranslate()

    def retranslate(self):
        self.hint.setText(i18n.tr("drop.hint"))
        self.sub.setText(i18n.tr("drop.sub"))
        self.fmt.setText(i18n.tr("drop.formats"))
        self.browse.setText(i18n.tr("drop.browse"))
        self.browse_dir.setText(i18n.tr("drop.browse_folder"))

    def _apply_style(self, active: bool):
        border = Palette.ORANGE if active else Palette.BORDER_STRONG
        bg = Palette.SURFACE_HOVER if active else Palette.BG_ELEV
        self.setStyleSheet(
            f"#DropZone {{ background: {bg};"
            f" border: 2px dashed {border}; border-radius: 14px; }}"
        )

    # drag events
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._apply_style(True)

    def dragLeaveEvent(self, e):
        self._apply_style(False)

    def dropEvent(self, e):
        self._apply_style(False)
        paths = [u.toLocalFile() for u in e.mimeData().urls()]
        files = _collect(paths)
        if files:
            self.files_added.emit(files)

    def _pick_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, i18n.tr("drop.browse"), "",
            "Images (*.jpg *.jpeg *.png *.webp *.tif *.tiff *.bmp *.heic *.heif)",
        )
        files = _collect(files)
        if files:
            self.files_added.emit(files)

    def _pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, i18n.tr("drop.browse_folder"))
        if d:
            files = _collect([d])
            if files:
                self.files_added.emit(files)
