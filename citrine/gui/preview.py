"""Before/after split-wipe preview with a draggable divider."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import i18n
from ..theme import Palette


class WipeCanvas(QWidget):
    """Paints `after` on top of `before`, clipped to a draggable vertical wipe."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._before: QPixmap | None = None
        self._after: QPixmap | None = None
        self._split = 0.5
        self._fit = True
        self._dragging = False
        self.setMinimumHeight(320)
        self.setMouseTracking(True)

    def set_images(self, before: QPixmap | None, after: QPixmap | None):
        self._before, self._after = before, after
        self._split = 0.5
        self.update()

    def set_fit(self, fit: bool):
        self._fit = fit
        self.update()

    def _target_rect(self, pm: QPixmap) -> QRect:
        aw, ah = self.width(), self.height()
        if self._fit:
            scaled = pm.size().scaled(aw, ah, Qt.KeepAspectRatio)
        else:  # 100%
            scaled = pm.size()
        x = (aw - scaled.width()) // 2
        y = (ah - scaled.height()) // 2
        return QRect(x, y, scaled.width(), scaled.height())

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(Palette.BG))
        if not self._before and not self._after:
            p.setPen(QColor(Palette.TEXT_MUTED))
            f = QFont(); f.setPointSize(11); p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter, i18n.tr("preview.empty"))
            return

        base = self._before or self._after
        rect = self._target_rect(base)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        if self._before:
            p.drawPixmap(rect, self._before)
        split_x = rect.left() + int(rect.width() * self._split)
        if self._after:
            clip = QRect(rect.left(), rect.top(),
                         split_x - rect.left(), rect.height())
            p.save(); p.setClipRect(clip); p.drawPixmap(rect, self._after); p.restore()

        # labels
        self._tag(p, rect.left() + 8, rect.top() + 8, i18n.tr("preview.after"),
                  Palette.ORANGE)
        self._tag(p, rect.right() - 60, rect.top() + 8, i18n.tr("preview.before"),
                  Palette.SURFACE)

        # divider handle
        pen = QPen(QColor(Palette.ORANGE)); pen.setWidth(2)
        p.setPen(pen)
        p.drawLine(split_x, rect.top(), split_x, rect.bottom())
        cy = rect.center().y()
        p.setBrush(QColor(Palette.ORANGE)); p.setPen(Qt.NoPen)
        p.drawEllipse(QPoint(split_x, cy), 9, 9)

    def _tag(self, p, x, y, text, color):
        p.setPen(Qt.NoPen); p.setBrush(QColor(color))
        p.drawRoundedRect(x, y, 52, 22, 6, 6)
        p.setPen(QColor("#17130C" if color == Palette.ORANGE else Palette.TEXT))
        p.drawText(QRect(x, y, 52, 22), Qt.AlignCenter, text)

    # dragging the wipe
    def mousePressEvent(self, e):
        self._dragging = True
        self._update_split(e.position().x())

    def mouseMoveEvent(self, e):
        if self._dragging:
            self._update_split(e.position().x())

    def mouseReleaseEvent(self, _):
        self._dragging = False

    def _update_split(self, mouse_x: float):
        base = self._before or self._after
        if not base:
            return
        rect = self._target_rect(base)
        if rect.width() <= 0:
            return
        self._split = min(1.0, max(0.0, (mouse_x - rect.left()) / rect.width()))
        self.update()


class PreviewPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)

        self.canvas = WipeCanvas()
        v.addWidget(self.canvas, 1)

        row = QHBoxLayout()
        self.title = QLabel(i18n.tr("preview.title"))
        self.title.setObjectName("SectionTitle")
        self.btn_fit = QPushButton(i18n.tr("preview.fit"))
        self.btn_actual = QPushButton(i18n.tr("preview.actual"))
        for b in (self.btn_fit, self.btn_actual):
            b.setCursor(Qt.PointingHandCursor); b.setCheckable(True)
        self.btn_fit.setChecked(True)
        self.btn_fit.clicked.connect(lambda: self._set_fit(True))
        self.btn_actual.clicked.connect(lambda: self._set_fit(False))
        row.addWidget(self.title)
        row.addStretch(1)
        row.addWidget(self.btn_fit)
        row.addWidget(self.btn_actual)
        v.addLayout(row)

    def _set_fit(self, fit: bool):
        self.btn_fit.setChecked(fit)
        self.btn_actual.setChecked(not fit)
        self.canvas.set_fit(fit)

    def show_pair(self, before_path: str | None, after_path: str | None):
        b = QPixmap(before_path) if before_path else None
        a = QPixmap(after_path) if after_path else None
        self.canvas.set_images(b, a)

    def retranslate(self):
        self.title.setText(i18n.tr("preview.title"))
        self.btn_fit.setText(i18n.tr("preview.fit"))
        self.btn_actual.setText(i18n.tr("preview.actual"))
