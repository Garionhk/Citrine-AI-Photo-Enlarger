"""Small reusable widgets styled by the black/orange theme."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)


class Card(QFrame):
    """Elevated rounded panel."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(16, 14, 16, 16)
        self._v.setSpacing(10)

    def layout(self) -> QVBoxLayout:  # type: ignore[override]
        return self._v

    def add(self, w: QWidget):
        self._v.addWidget(w)
        return w


def section_title(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("SectionTitle")
    return lbl


def muted(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("Muted")
    return lbl


class SegmentedControl(QWidget):
    """Row of mutually-exclusive chip buttons. Emits the selected key."""

    changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(8)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        self._group.buttonClicked.connect(self._on_click)

    def add_segment(self, key: str, title: str, subtitle: str = "", tooltip: str = ""):
        btn = QPushButton()
        btn.setObjectName("Chip")
        btn.setCheckable(True)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setText(f"{title}\n{subtitle}" if subtitle else title)
        if tooltip:
            btn.setToolTip(tooltip)
        btn.setProperty("segKey", key)
        self._buttons[key] = btn
        self._group.addButton(btn)
        self._row.addWidget(btn)
        return btn

    def add_stretch(self):
        self._row.addStretch(1)

    def _on_click(self, btn: QPushButton):
        self.changed.emit(btn.property("segKey"))

    def set_current(self, key: str):
        if key in self._buttons:
            self._buttons[key].setChecked(True)

    def current(self) -> str | None:
        for key, btn in self._buttons.items():
            if btn.isChecked():
                return key
        return None

    def set_enabled_key(self, key: str, enabled: bool):
        if key in self._buttons:
            self._buttons[key].setEnabled(enabled)


class PrimaryButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("Primary")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(38)
