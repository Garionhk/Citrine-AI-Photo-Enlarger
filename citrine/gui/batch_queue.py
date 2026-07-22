"""Batch queue list with per-item status + progress."""
from __future__ import annotations

from enum import Enum
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar,
    QVBoxLayout, QWidget,
)

from .. import i18n
from ..theme import Palette


class Status(Enum):
    WAITING = "waiting"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


class QueueItemWidget(QWidget):
    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self.output_path: str | None = None
        self.status = Status.WAITING

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(2)
        self.name = QLabel(Path(path).name)
        self.name.setStyleSheet("font-weight: 600;")
        self.state = QLabel(i18n.tr("status.waiting"))
        self.state.setObjectName("Subtle")
        left.addWidget(self.name)
        left.addWidget(self.state)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setFixedWidth(120)
        self.bar.setVisible(False)

        self.badge = QLabel("•")
        self.badge.setFixedWidth(16)
        self._set_badge(Palette.TEXT_MUTED)

        row.addWidget(self.badge)
        row.addLayout(left, 1)
        row.addWidget(self.bar)

    def _set_badge(self, color: str):
        self.badge.setStyleSheet(f"color: {color}; font-size: 20px;")

    def set_status(self, status: Status, pct: float = 0.0):
        self.status = status
        if status == Status.WAITING:
            self.state.setText(i18n.tr("status.waiting"))
            self.bar.setVisible(False)
            self._set_badge(Palette.TEXT_MUTED)
        elif status == Status.PROCESSING:
            self.state.setText(i18n.tr("status.processing", pct=int(pct)))
            self.bar.setVisible(True)
            self.bar.setValue(int(pct))
            self._set_badge(Palette.ORANGE)
        elif status == Status.DONE:
            self.state.setText(i18n.tr("status.done"))
            self.bar.setVisible(False)
            self._set_badge(Palette.OK)
        elif status == Status.FAILED:
            self.state.setText(i18n.tr("status.failed"))
            self.bar.setVisible(False)
            self._set_badge(Palette.ERROR)


class BatchQueue(QWidget):
    selection_changed = Signal(str)   # emits path of selected item

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)

        self.title = QLabel(i18n.tr("batch.title"))
        self.title.setObjectName("SectionTitle")
        v.addWidget(self.title)

        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.SingleSelection)
        self.list.itemSelectionChanged.connect(self._on_select)
        v.addWidget(self.list, 1)

        self.empty = QLabel(i18n.tr("batch.empty"))
        self.empty.setObjectName("Muted")
        self.empty.setAlignment(Qt.AlignCenter)
        v.addWidget(self.empty)

        self._widgets: dict[str, QueueItemWidget] = {}
        self._refresh_empty()

    def _refresh_empty(self):
        self.empty.setVisible(self.list.count() == 0)

    def add_files(self, files: list[str]):
        for f in files:
            if f in self._widgets:
                continue
            item = QListWidgetItem(self.list)
            w = QueueItemWidget(f)
            item.setSizeHint(QSize(0, 58))
            self.list.addItem(item)
            self.list.setItemWidget(item, w)
            self._widgets[f] = w
        self._refresh_empty()
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)

    def clear(self):
        self.list.clear()
        self._widgets.clear()
        self._refresh_empty()

    def paths(self) -> list[str]:
        return list(self._widgets.keys())

    def pending_paths(self) -> list[str]:
        return [p for p, w in self._widgets.items()
                if w.status in (Status.WAITING, Status.FAILED)]

    def widget_for(self, path: str) -> QueueItemWidget | None:
        return self._widgets.get(path)

    def set_status(self, path: str, status: Status, pct: float = 0.0):
        w = self._widgets.get(path)
        if w:
            w.set_status(status, pct)

    def reset_all(self):
        """Put every item back to WAITING so a regenerate reprocesses them."""
        for w in self._widgets.values():
            w.set_status(Status.WAITING)

    def set_output(self, path: str, output: str):
        w = self._widgets.get(path)
        if w:
            w.output_path = output

    def _on_select(self):
        items = self.list.selectedItems()
        if not items:
            return
        w = self.list.itemWidget(items[0])
        if isinstance(w, QueueItemWidget):
            self.selection_changed.emit(w.path)

    def retranslate(self):
        self.title.setText(i18n.tr("batch.title"))
        self.empty.setText(i18n.tr("batch.empty"))
        for w in self._widgets.values():
            w.set_status(w.status)
