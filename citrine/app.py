"""Application entry point: single instance, theme, logging, main window."""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QSharedMemory
from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME, __version__
from .config import Config
from .gpu import detect_gpu
from .logging_setup import setup_logging
from .paths import Paths, default_data_dir, resource
from .theme import apply_theme

log = logging.getLogger(__name__)


def _resolve_paths(config_probe: Paths) -> Paths:
    """Honour a user-set data_dir from config, else default."""
    cfg = Config.load(config_probe.config_file)
    custom = cfg.get("data_dir")
    if custom:
        try:
            return Paths(custom)
        except Exception:
            log.warning("Custom data_dir invalid; using default")
    return config_probe


MODEL_FILES = {"7b_q4": "seedvr2_ema_7b-Q4_K_M.gguf",
               "3b_q4": "seedvr2_ema_3b-Q4_K_M.gguf"}


def _auto_select_model(config: Config, paths: Paths, gpu) -> None:
    """Pick the SeedVR2 model that fits this GPU's VRAM (portable builds ship both).

    Skipped once the user picks a model explicitly (seedvr2.auto_model = False).
    Also corrects a configured model whose weights aren't present.
    """
    if not config.get("seedvr2.installed"):
        return
    models_dir = paths.seedvr2_dir / "models"
    current = config.get("seedvr2.model", "7b_q4")
    have_current = (models_dir / MODEL_FILES.get(current, "")).exists()
    if not config.get("seedvr2.auto_model", True) and have_current:
        return

    rec = gpu.recommended_model()
    if rec and (models_dir / MODEL_FILES[rec]).exists():
        if rec != current:
            log.info("auto-selected SeedVR2 model %s for %.1fGB VRAM", rec, gpu.vram_gb)
            config.set("seedvr2.model", rec)
            config.save()
        return
    if not have_current:  # configured weights missing; fall back to whatever we have
        for key, fname in MODEL_FILES.items():
            if (models_dir / fname).exists():
                log.warning("configured model %s missing; using %s", current, key)
                config.set("seedvr2.model", key)
                config.save()
                return


def main() -> int:
    # Windows: distinct AppUserModelID so the taskbar shows our icon and groups
    # windows under "Citrine Photo" rather than under the Python host.
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "GarionHK.CitrinePhoto")
        except Exception:  # noqa: BLE001
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)

    # single instance guard
    shared = QSharedMemory("CitrinePhoto_SingleInstance")
    if not shared.create(1):
        QMessageBox.information(None, APP_NAME, "Citrine Photo 已在執行中。")
        return 0

    # HEIC/HEIF input support (optional dependency)
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except Exception:  # noqa: BLE001
        pass

    paths = _resolve_paths(Paths(default_data_dir()))
    log_file = setup_logging(paths.logs_dir)
    log.info("=== %s v%s starting ===", APP_NAME, __version__)
    log.info("data dir: %s | log: %s", paths.data_dir, log_file)

    config = Config.load(paths.config_file)
    apply_theme(app)

    # app / taskbar / window icon
    try:
        from PySide6.QtGui import QIcon
        icon_file = resource("icon.png")
        if icon_file.exists():
            app.setWindowIcon(QIcon(str(icon_file)))
    except Exception:  # noqa: BLE001
        pass

    gpu = detect_gpu()
    _auto_select_model(config, paths, gpu)

    from .gui.main_window import MainWindow
    win = MainWindow(config, paths, gpu)
    win.show()

    rc = app.exec()
    shared.detach()
    return rc


if __name__ == "__main__":
    sys.exit(main())
