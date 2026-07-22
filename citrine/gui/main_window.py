"""Main application window."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QPushButton, QScrollArea, QSlider, QSplitter,
    QStatusBar, QVBoxLayout, QWidget,
)

from .. import WINDOW_TITLE, __version__, i18n
from ..config import Config
from ..engines.protocol import UpscaleRequest
from ..engines.pipeline import predicted_dims
from ..engines.worker import EngineWorker
from ..gpu import GpuInfo
from ..paths import Paths
from ..theme import Palette
from .batch_queue import BatchQueue, Status
from .drop_zone import DropZone
from .preview import PreviewPanel
from .settings_dialog import SettingsDialog
from .widgets import Card, PrimaryButton, SegmentedControl, muted, section_title

log = logging.getLogger(__name__)

PRESETS = [("2", 2.0), ("8", 8.0), ("16", 16.0), ("24", 24.0)]


class MainWindow(QMainWindow):
    def __init__(self, config: Config, paths: Paths, gpu: GpuInfo):
        super().__init__()
        self.config = config
        self.paths = paths
        self.gpu = gpu
        self.worker: EngineWorker | None = None
        self._queue_order: list[str] = []
        self._current_path: str | None = None
        self._batch_running = False
        self._t_start = 0.0

        i18n.set_language(config.get("language", "zh-Hant"))
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1180, 760)
        self.setMinimumSize(940, 620)

        self._build_ui()
        self._restore_geometry()
        self._update_status_bar()

    # ---------------------------------------------------------------- UI build
    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 8)
        root.setSpacing(12)
        root.addLayout(self._build_header())

        split = QSplitter(Qt.Horizontal)
        split.addWidget(self._build_left())
        split.addWidget(self._build_right())
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([420, 760])
        root.addWidget(split, 1)

        self.setCentralWidget(central)
        self.setStatusBar(self._build_statusbar())

    def _build_header(self) -> QHBoxLayout:
        h = QHBoxLayout()
        dot = QLabel("◆")
        dot.setStyleSheet(f"color: {Palette.ORANGE}; font-size: 22px;")
        title = QLabel("Citrine Photo")
        title.setObjectName("H1")
        sub = QLabel(i18n.tr("app.subtitle"))
        sub.setObjectName("Subtle")
        self._hdr_sub = sub
        h.addWidget(dot)
        h.addWidget(title)
        h.addSpacing(8)
        h.addWidget(sub)
        h.addStretch(1)
        self.btn_settings = QPushButton("⚙  " + i18n.tr("settings.title"))
        self.btn_settings.setCursor(Qt.PointingHandCursor)
        self.btn_settings.clicked.connect(self._open_settings)
        h.addWidget(self.btn_settings)
        return h

    def _build_left(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 8, 0)
        col.setSpacing(12)

        # drop zone
        self.drop = DropZone()
        self.drop.files_added.connect(self._on_files)
        col.addWidget(self.drop)

        # engine selector
        eng_card = Card()
        eng_card.add(section_title(i18n.tr("engine.label")))
        self.engine_seg = SegmentedControl()
        self.engine_seg.add_segment("auto", i18n.tr("engine.auto"))
        self.engine_seg.add_segment("fast", i18n.tr("engine.fast"),
                                    i18n.tr("engine.fast.sub"))
        pro_tip = "" if self._pro_ok() else i18n.tr("engine.pro.unavailable")
        self.engine_seg.add_segment("pro", i18n.tr("engine.pro"),
                                    i18n.tr("engine.pro.sub"), pro_tip)
        self.engine_seg.set_enabled_key("pro", self._pro_ok())
        self.engine_seg.set_current(self.config.get("engine_mode", "auto"))
        self.engine_seg.changed.connect(self._on_engine_changed)
        eng_card.add(self.engine_seg)
        col.addWidget(eng_card)

        # target size
        tgt_card = Card()
        tgt_card.add(section_title(i18n.tr("target.label")))
        self.target_seg = SegmentedControl()
        for key, _mp in PRESETS:
            self.target_seg.add_segment(key, i18n.tr("target.mp", mp=key))
        self.target_seg.add_segment("custom", i18n.tr("target.custom"))
        self.target_seg.changed.connect(self._on_target_changed)
        tgt_card.add(self.target_seg)

        custom_row = QHBoxLayout()
        self.custom_mp = QDoubleSpinBox()
        self.custom_mp.setRange(0.5, 150.0)
        self.custom_mp.setSingleStep(1.0)
        self.custom_mp.setSuffix(" MP")
        self.custom_mp.setValue(float(self.config.get("target_mp", 16.0)))
        self.custom_mp.valueChanged.connect(self._update_predicted)
        self.custom_mp.setVisible(False)
        custom_row.addWidget(self.custom_mp)
        custom_row.addStretch(1)
        cw = QWidget(); cw.setLayout(custom_row)
        self._custom_wrap = cw
        tgt_card.add(cw)

        self.predicted = muted(i18n.tr("target.predicted", w="—", h="—", mp="—"))
        tgt_card.add(self.predicted)
        col.addWidget(tgt_card)

        # options
        col.addWidget(self._build_options())

        # actions — row 1: Start / Cancel ; row 2: Regenerate / Clear
        act_col = QVBoxLayout()
        act_col.setSpacing(8)
        row_top = QHBoxLayout()
        self.btn_start = PrimaryButton(i18n.tr("action.start"))
        self.btn_start.clicked.connect(self._start)
        self.btn_cancel = QPushButton(i18n.tr("action.cancel"))
        self.btn_cancel.setObjectName("Danger")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._cancel)
        row_top.addWidget(self.btn_start, 2)
        row_top.addWidget(self.btn_cancel, 1)

        row_bot = QHBoxLayout()
        self.btn_regen = QPushButton(i18n.tr("action.regen"))
        self.btn_regen.setToolTip(i18n.tr("action.regen.tip"))
        self.btn_regen.clicked.connect(self._regen)
        self.btn_clear = QPushButton(i18n.tr("action.clear"))
        self.btn_clear.clicked.connect(self._clear_queue)
        row_bot.addWidget(self.btn_regen, 1)
        row_bot.addWidget(self.btn_clear, 1)

        act_col.addLayout(row_top)
        act_col.addLayout(row_bot)
        aw = QWidget(); aw.setLayout(act_col)
        col.addWidget(aw)
        col.addStretch(1)

        scroll.setWidget(inner)
        scroll.setMinimumWidth(400)
        scroll.setMaximumWidth(480)

        # init target selection
        self._select_initial_target()
        return scroll

    def _build_options(self) -> Card:
        card = Card()
        card.add(section_title(i18n.tr("opt.title")))

        # --- Fast engine options ---
        self.fast_box = QWidget()
        fb = QVBoxLayout(self.fast_box)
        fb.setContentsMargins(0, 0, 0, 0)
        fb.setSpacing(8)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel(i18n.tr("opt.model")))
        self.fast_model = QComboBox()
        self.fast_model.addItem(i18n.tr("opt.model.photo"), "realesrgan-x4plus")
        self.fast_model.addItem(i18n.tr("opt.model.anime"), "realesrgan-x4plus-anime")
        idx = self.fast_model.findData(self.config.get("ncnn.model"))
        self.fast_model.setCurrentIndex(max(0, idx))
        r1.addWidget(self.fast_model, 1)
        fb.addLayout(r1)
        self.face_restore = QCheckBox(i18n.tr("opt.face_restore"))
        self.face_restore.setChecked(bool(self.config.get("ncnn.face_restore")))
        fb.addWidget(self.face_restore)
        card.add(self.fast_box)

        # --- Pro engine options ---
        self.pro_box = QWidget()
        pb = QVBoxLayout(self.pro_box)
        pb.setContentsMargins(0, 0, 0, 0)
        pb.setSpacing(8)
        pr = QHBoxLayout()
        pr.addWidget(QLabel(i18n.tr("opt.pro_model")))
        self.pro_model = QComboBox()
        self.pro_model.addItem("7B (Q4_K_M)", "7b_q4")
        self.pro_model.addItem("3B (Q4_K_M)", "3b_q4")
        idx = self.pro_model.findData(self.config.get("seedvr2.model"))
        self.pro_model.setCurrentIndex(max(0, idx))
        # `activated` fires only on user interaction: an explicit pick pins the
        # model and disables VRAM auto-selection on subsequent launches.
        self.pro_model.activated.connect(
            lambda _i: self.config.set("seedvr2.auto_model", False))
        pr.addWidget(self.pro_model, 1)
        pb.addLayout(pr)
        sr = QHBoxLayout()
        sr.addWidget(QLabel(i18n.tr("opt.seed")))
        self.seed_spin = QDoubleSpinBox()
        self.seed_spin.setDecimals(0)
        self.seed_spin.setRange(0, 2_147_483_647)
        self.seed_spin.setValue(float(self.config.get("seed", 369)))
        sr.addWidget(self.seed_spin, 1)
        self.seed_fixed = QPushButton()
        self.seed_fixed.setCheckable(True)
        self.seed_fixed.setChecked(bool(self.config.get("seed_fixed", True)))
        self.seed_fixed.setObjectName("Chip")
        self._update_seed_label()
        self.seed_fixed.clicked.connect(self._update_seed_label)
        sr.addWidget(self.seed_fixed)
        pb.addLayout(sr)
        self.low_vram = QCheckBox(i18n.tr("opt.low_vram"))
        self.low_vram.setChecked(bool(self.config.get("seedvr2.low_vram")))
        pb.addWidget(self.low_vram)
        card.add(self.pro_box)

        # --- output format (shared) ---
        card.add(muted("—"))
        fr = QHBoxLayout()
        fr.addWidget(QLabel(i18n.tr("opt.format")))
        self.fmt = QComboBox()
        self.fmt.addItem("PNG", "png")
        self.fmt.addItem("JPEG", "jpeg")
        idx = self.fmt.findData(self.config.get("output_format"))
        self.fmt.setCurrentIndex(max(0, idx))
        self.fmt.currentIndexChanged.connect(self._toggle_quality)
        fr.addWidget(self.fmt, 1)
        card.add_layout = card.layout().addLayout  # helper
        card.layout().addLayout(fr)

        self.quality_row = QWidget()
        qr = QHBoxLayout(self.quality_row)
        qr.setContentsMargins(0, 0, 0, 0)
        qr.addWidget(QLabel(i18n.tr("opt.quality")))
        self.quality = QSlider(Qt.Horizontal)
        self.quality.setRange(80, 100)
        self.quality.setValue(int(self.config.get("jpeg_quality", 95)))
        self.quality_val = QLabel(str(self.quality.value()))
        self.quality.valueChanged.connect(
            lambda v: self.quality_val.setText(str(v)))
        qr.addWidget(self.quality, 1)
        qr.addWidget(self.quality_val)
        card.layout().addWidget(self.quality_row)

        self.keep_exif = QCheckBox(i18n.tr("opt.keep_exif"))
        self.keep_exif.setChecked(bool(self.config.get("keep_exif", True)))
        card.layout().addWidget(self.keep_exif)

        self._toggle_quality()
        self._sync_option_visibility()
        return card

    def _build_right(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(8, 0, 0, 0)
        v.setSpacing(12)

        self.preview = PreviewPanel()
        prev_card = Card()
        prev_card.layout().addWidget(self.preview)
        v.addWidget(prev_card, 3)

        self.queue = BatchQueue()
        self.queue.selection_changed.connect(self._on_queue_select)
        q_card = Card()
        q_card.layout().addWidget(self.queue)
        v.addWidget(q_card, 2)
        return w

    def _build_statusbar(self) -> QStatusBar:
        sb = QStatusBar()
        self.lbl_gpu = QLabel()
        self.lbl_engine = QLabel()
        self.lbl_elapsed = QLabel()
        sb.addWidget(self.lbl_gpu)
        sb.addWidget(QLabel("   "))
        sb.addWidget(self.lbl_engine)
        sb.addPermanentWidget(self.lbl_elapsed)
        return sb

    # ---------------------------------------------------------------- helpers
    def _pro_ok(self) -> bool:
        return self.gpu.has_nvidia and bool(self.config.get("seedvr2.installed"))

    def _current_target_mp(self) -> float:
        key = self.target_seg.current()
        if key == "custom" or key is None:
            return float(self.custom_mp.value())
        for k, mp in PRESETS:
            if k == key:
                return mp
        return 16.0

    def _select_initial_target(self):
        mp = float(self.config.get("target_mp", 16.0))
        match = next((k for k, v in PRESETS if v == mp), None)
        if match:
            self.target_seg.set_current(match)
        else:
            self.target_seg.set_current("custom")
            self._custom_wrap.setVisible(True)
            self.custom_mp.setVisible(True)
        self._update_predicted()

    def _update_seed_label(self):
        fixed = self.seed_fixed.isChecked()
        self.seed_fixed.setText(("🔒 " + i18n.tr("opt.seed.fixed")) if fixed
                                else ("🎲 " + i18n.tr("opt.seed.random")))

    def _toggle_quality(self):
        self.quality_row.setVisible(self.fmt.currentData() == "jpeg")

    def _sync_option_visibility(self):
        mode = self.engine_seg.current() or "auto"
        show_pro = mode == "pro" or (mode == "auto" and self._pro_ok())
        self.pro_box.setVisible(show_pro)
        self.fast_box.setVisible(not show_pro or mode == "auto")
        if mode == "auto":  # in auto, show both so user sees what applies
            self.fast_box.setVisible(True)

    def _resolve_engine(self) -> str:
        """auto → pro if usable else fast."""
        mode = self.engine_seg.current() or "auto"
        if mode == "pro":
            return "pro"
        if mode == "fast":
            return "fast"
        return "pro" if self._pro_ok() else "fast"

    # ---------------------------------------------------------------- events
    def _on_files(self, files: list[str]):
        self.queue.add_files(files)
        for f in files:
            if f not in self._queue_order:
                self._queue_order.append(f)
        if self._current_path is None and files:
            self._show_source(files[0])

    def _on_engine_changed(self, key: str):
        self.config.set("engine_mode", key)
        self._sync_option_visibility()

    def _on_target_changed(self, key: str):
        is_custom = key == "custom"
        self._custom_wrap.setVisible(is_custom)
        self.custom_mp.setVisible(is_custom)
        self._update_predicted()

    def _on_queue_select(self, path: str):
        w = self.queue.widget_for(path)
        if w and w.output_path and Path(w.output_path).exists():
            self.preview.show_pair(path, w.output_path)
        else:
            self._show_source(path)

    def _show_source(self, path: str):
        self._current_path = path
        self.preview.show_pair(path, None)
        self._update_predicted()

    def _update_predicted(self):
        mp = self._current_target_mp()
        if self._current_path and Path(self._current_path).exists():
            try:
                with Image.open(self._current_path) as im:
                    w, h = im.size
                pw, ph = predicted_dims(w, h, mp)
                out_mp = round(pw * ph / 1e6, 1)
                self.predicted.setText(
                    i18n.tr("target.predicted", w=pw, h=ph, mp=out_mp))
                return
            except Exception:
                pass
        self.predicted.setText(i18n.tr("target.predicted", w="—", h="—", mp=mp))

    # ---------------------------------------------------------------- run
    def _output_path_for(self, src: str, engine: str, face: bool) -> str:
        """Tagged, never-overwriting output name.

        `<stem>_realesrgan[_face].ext` or `<stem>_seedvr2.ext`; if that already
        exists, append _1, _2, … so a regenerate never clobbers a prior result.
        """
        out_dir = self.config.get("output_dir") or str(self.paths.default_output_dir())
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        stem = Path(src).stem
        ext = "jpg" if self.fmt.currentData() == "jpeg" else "png"
        parts = [stem, "seedvr2" if engine == "pro" else "realesrgan"]
        if engine == "fast" and face:
            parts.append("face")
        base = "_".join(parts)
        candidate = Path(out_dir) / f"{base}.{ext}"
        n = 1
        while candidate.exists():
            candidate = Path(out_dir) / f"{base}_{n}.{ext}"
            n += 1
        return str(candidate)

    def _build_request(self, src: str, engine: str | None = None) -> UpscaleRequest:
        engine = engine or self._resolve_engine()
        face = self.face_restore.isChecked()
        return UpscaleRequest(
            input=src,
            output=self._output_path_for(src, engine, face),
            target_mp=self._current_target_mp(),
            seed=int(self.seed_spin.value()),
            face_restore=face,
            model=(self.pro_model.currentData() if engine == "pro"
                   else self.fast_model.currentData()),
        )

    def _persist_settings(self):
        self.config.set("target_mp", self._current_target_mp())
        self.config.set("output_format", self.fmt.currentData())
        self.config.set("jpeg_quality", self.quality.value())
        self.config.set("keep_exif", self.keep_exif.isChecked())
        self.config.set("seed", int(self.seed_spin.value()))
        self.config.set("seed_fixed", self.seed_fixed.isChecked())
        self.config.set("ncnn.model", self.fast_model.currentData())
        self.config.set("ncnn.face_restore", self.face_restore.isChecked())
        self.config.set("seedvr2.model", self.pro_model.currentData())
        self.config.set("seedvr2.low_vram", self.low_vram.isChecked())
        self.config.save()

    def _start(self):
        pending = [p for p in self._queue_order if p in self.queue.pending_paths()]
        if not pending:
            QMessageBox.information(self, "Citrine Photo", i18n.tr("batch.empty"))
            return
        self._persist_settings()
        self._batch_running = True
        self._batch_pending = pending
        self.btn_start.setEnabled(False)
        self.btn_regen.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self._t_start = time.time()
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.timeout.connect(self._tick_elapsed)
        self._elapsed_timer.start(500)
        self._process_next()

    def _process_next(self):
        if not self._batch_running or not self._batch_pending:
            self._finish_batch()
            return
        src = self._batch_pending.pop(0)
        self._current_job = src
        self.queue.set_status(src, Status.PROCESSING, 0)
        engine = self._resolve_engine()
        self.lbl_engine.setText(i18n.tr("statusbar.engine",
                                        engine=self._engine_label(engine)))
        req = self._build_request(src, engine)
        # parent=self: Qt owns the QThread's lifetime. Without a parent, advancing
        # to the next image reassigns self.worker and drops the previous thread's
        # last Python ref while it is still finishing → "QThread: Destroyed while
        # thread is still running" → hard crash after the first image.
        self.worker = EngineWorker(req, engine, self.paths, parent=self)
        self.worker.progress.connect(self._on_progress)
        self.worker.logline.connect(lambda m, l: log.log(
            logging.WARNING if l == "warn" else logging.INFO, "engine: %s", m))
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self.worker.deleteLater)  # free when truly done
        self.worker.start()

    def _on_progress(self, pct: float, _stage: str):
        if self._current_job:
            self.queue.set_status(self._current_job, Status.PROCESSING, pct)

    def _on_done(self, ev: dict):
        src = self._current_job
        if src:
            self.queue.set_status(src, Status.DONE, 100)
            self.queue.set_output(src, ev.get("output", ""))
            if src == self._current_path or self._current_path is None:
                self.preview.show_pair(src, ev.get("output"))
        self._process_next()

    def _on_failed(self, ev: dict):
        src = self._current_job
        if src:
            self.queue.set_status(src, Status.FAILED)
        code = ev.get("code", "")
        if code == "OOM":
            self._show_oom_dialog(ev)
        elif code == "CANCELLED":
            pass
        else:
            log.error("engine error: %s", ev)
        self._process_next()

    def _finish_batch(self):
        self._batch_running = False
        # drop our ref: the worker is parented to self and finished→deleteLater,
        # so Qt frees it. Keeping the Python name would let _cancel/closeEvent
        # touch an already-deleted C++ object.
        self.worker = None
        self._current_job = None
        self.btn_start.setEnabled(True)
        self.btn_regen.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        if hasattr(self, "_elapsed_timer"):
            self._elapsed_timer.stop()
        if self.config.get("open_output_after"):
            self._open_output_folder()

    def _regen(self):
        """Re-run every item in the queue with the current settings — no need to
        re-add files. Never overwrites: outputs get a new numbered name."""
        if self._batch_running:
            return
        if not self.queue.paths():
            QMessageBox.information(self, "Citrine Photo", i18n.tr("batch.empty"))
            return
        self.queue.reset_all()          # DONE/FAILED → WAITING
        self._start()

    def _cancel(self):
        self._batch_running = False
        self._batch_pending = []
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(3000)
        if self._current_job:
            w = self.queue.widget_for(self._current_job)
            if w and w.status == Status.PROCESSING:
                self.queue.set_status(self._current_job, Status.WAITING)
        self._finish_batch()

    def _clear_queue(self):
        if self._batch_running:
            return
        self.queue.clear()
        self._queue_order.clear()
        self._current_path = None
        self.preview.show_pair(None, None)

    def _tick_elapsed(self):
        self.lbl_elapsed.setText(
            i18n.tr("statusbar.elapsed", sec=int(time.time() - self._t_start)))

    # ---------------------------------------------------------------- dialogs
    def _show_oom_dialog(self, ev: dict):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(i18n.tr("err.oom.title"))
        box.setText(i18n.tr("err.oom.body"))
        box.setInformativeText(
            "• " + i18n.tr("err.oom.opt_3b") + "\n"
            "• " + i18n.tr("err.oom.opt_mp") + "\n"
            "• " + i18n.tr("err.oom.opt_lowvram") + "\n"
            "• " + i18n.tr("err.oom.opt_fast")
        )
        box.exec()

    def _open_settings(self):
        dlg = SettingsDialog(self.config, self.paths, self.gpu, self)
        if dlg.exec():
            i18n.set_language(self.config.get("language", "zh-Hant"))
            self._retranslate()
            self._update_status_bar()

    def _open_output_folder(self):
        out_dir = self.config.get("output_dir") or str(self.paths.default_output_dir())
        try:
            if sys.platform == "win32":
                os.startfile(out_dir)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", out_dir])
        except Exception:
            pass

    def _engine_label(self, engine: str) -> str:
        return i18n.tr("engine.pro") if engine == "pro" else i18n.tr("engine.fast")

    def _update_status_bar(self):
        if self.gpu.has_nvidia:
            self.lbl_gpu.setText(i18n.tr(
                "statusbar.gpu", gpu=f"{self.gpu.name} · {self.gpu.vram_gb}GB"))
        else:
            self.lbl_gpu.setText(i18n.tr("statusbar.gpu.none"))
        self.lbl_engine.setText(i18n.tr(
            "statusbar.engine", engine=self._engine_label(self._resolve_engine())))
        self.lbl_elapsed.setText(i18n.tr("statusbar.ready"))

    def _retranslate(self):
        self.setWindowTitle(WINDOW_TITLE)
        self._hdr_sub.setText(i18n.tr("app.subtitle"))
        self.btn_settings.setText("⚙  " + i18n.tr("settings.title"))
        self.btn_start.setText(i18n.tr("action.start"))
        self.btn_cancel.setText(i18n.tr("action.cancel"))
        self.btn_clear.setText(i18n.tr("action.clear"))
        self.btn_regen.setText(i18n.tr("action.regen"))
        self.btn_regen.setToolTip(i18n.tr("action.regen.tip"))
        self.drop.retranslate()
        self.preview.retranslate()
        self.queue.retranslate()
        self._update_seed_label()
        self._update_predicted()

    # ---------------------------------------------------------------- window
    def _restore_geometry(self):
        geo = self.config.get("window.geometry")
        if geo:
            try:
                from PySide6.QtCore import QByteArray
                self.restoreGeometry(QByteArray.fromHex(geo.encode()))
            except Exception:
                pass

    def closeEvent(self, e):
        if self._batch_running:
            self._cancel()
        try:
            self.config.set("window.geometry",
                            bytes(self.saveGeometry().toHex()).decode())
            self._persist_settings()
        except Exception:
            pass
        super().closeEvent(e)
