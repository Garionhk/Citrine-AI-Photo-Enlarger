"""Localization. Traditional Chinese (default) + English.

All user-facing strings go through tr(). Missing keys fall back to the key
itself so nothing crashes, and dev sees the gap immediately.
"""
from __future__ import annotations

LOCALES: dict[str, dict[str, str]] = {
    "zh-Hant": {
        # app / window
        "app.title": "Citrine Photo — 照片放大修復",
        "app.subtitle": "AI 照片放大 · 去模糊 · 銳化",
        # drop zone
        "drop.hint": "拖曳照片到此處",
        "drop.sub": "或點擊選擇檔案 / 資料夾（可批次）",
        "drop.formats": "支援 JPG · PNG · WebP · TIFF · BMP · HEIC",
        "drop.browse": "選擇檔案…",
        "drop.browse_folder": "選擇資料夾…",
        # engine
        "engine.label": "引擎",
        "engine.auto": "自動",
        "engine.fast": "快速",
        "engine.fast.sub": "Real-ESRGAN",
        "engine.pro": "高品質",
        "engine.pro.sub": "SeedVR2",
        "engine.pro.unavailable": "需要 NVIDIA GPU（20xx–50xx）並安裝 SeedVR2",
        "engine.pro.not_installed": "尚未安裝 SeedVR2，請至設定安裝",
        # target size
        "target.label": "輸出尺寸",
        "target.custom": "自訂",
        "target.predicted": "預估輸出：{w} × {h}（{mp} MP）",
        "target.mp": "{mp} MP",
        # options
        "opt.title": "選項",
        "opt.model": "模型",
        "opt.model.photo": "照片",
        "opt.model.anime": "動漫",
        "opt.face_restore": "臉部修復（GFPGAN）",
        "opt.seed": "種子",
        "opt.seed.fixed": "固定",
        "opt.seed.random": "隨機",
        "opt.pro_model": "模型",
        "opt.low_vram": "低 VRAM 模式",
        "opt.format": "輸出格式",
        "opt.quality": "品質",
        "opt.keep_exif": "保留 EXIF",
        # preview
        "preview.title": "預覽",
        "preview.empty": "處理完成後在此比對前後效果",
        "preview.before": "原圖",
        "preview.after": "結果",
        "preview.fit": "符合視窗",
        "preview.actual": "100%",
        # batch / actions
        "batch.title": "佇列",
        "batch.empty": "尚未加入任何照片",
        "action.start": "開始處理",
        "action.cancel": "取消",
        "action.clear": "清空佇列",
        "action.regen": "重新生成",
        "action.regen.tip": "以目前的設定重新處理佇列中的所有照片，不需重新拖曳；輸出檔名會自動加上編號，不會覆蓋。",
        "status.waiting": "等待中",
        "status.processing": "處理中 {pct}%",
        "status.done": "完成",
        "status.failed": "失敗",
        # status bar
        "statusbar.gpu": "GPU：{gpu}",
        "statusbar.gpu.none": "GPU：未偵測到（CPU 模式）",
        "statusbar.engine": "引擎：{engine}",
        "statusbar.ready": "就緒",
        "statusbar.elapsed": "耗時 {sec}s",
        # settings
        "settings.title": "設定",
        "settings.language": "語言",
        "settings.data_dir": "資料夾位置",
        "settings.output_dir": "預設輸出資料夾",
        "settings.engine_mgmt": "引擎管理",
        "settings.install_seedvr2": "安裝 SeedVR2",
        "settings.uninstall_seedvr2": "移除 SeedVR2",
        "settings.open_after": "完成後開啟輸出資料夾",
        "settings.view_log": "檢視記錄檔",
        "settings.browse": "瀏覽…",
        "settings.installed": "已安裝（{size}）",
        "settings.not_installed": "未安裝",
        "settings.save": "儲存",
        "settings.cancel": "取消",
        # dialogs / errors
        "err.oom.title": "CUDA 記憶體不足",
        "err.oom.body": "顯示記憶體不足。您可以：",
        "err.oom.opt_3b": "改用 3B 模型",
        "err.oom.opt_mp": "降低輸出尺寸",
        "err.oom.opt_lowvram": "啟用低 VRAM 模式",
        "err.oom.opt_fast": "改用快速引擎",
        "err.crash.title": "引擎發生錯誤",
        "err.crash.open_log": "開啟記錄檔",
        "err.no_engine": "找不到 Real-ESRGAN 執行檔，請確認引擎已安裝。",
        "common.close": "關閉",
        "common.ok": "確定",
        # install wizard (SeedVR2, Phase 4)
        "wizard.title": "安裝 SeedVR2 高品質引擎",
        "wizard.intro": "SeedVR2 需下載約 8–9 GB（PyTorch cu128、embedded Python、模型權重）。安裝過程可隨時取消，並支援中斷後續傳。",
        "wizard.model": "模型",
        "wizard.model.rec": "（建議）",
        "wizard.disk_required": "需要空間：約 {size}",
        "wizard.disk_available": "可用空間：{size}",
        "wizard.insufficient_disk": "磁碟空間不足，請釋放空間後再試。",
        "wizard.start": "開始安裝",
        "wizard.cancel": "取消",
        "wizard.close": "關閉",
        "wizard.step": "步驟 {n}/{total}：{name}",
        "wizard.step.python": "下載並設定 embedded Python",
        "wizard.step.pip": "安裝 PyTorch (cu128) 與相依套件",
        "wizard.step.models": "下載模型權重",
        "wizard.step.extract": "解壓引擎程式",
        "wizard.step.vendor": "下載 SeedVR2 推論程式與相依套件",
        "wizard.step.smoke": "煙霧測試",
        "wizard.eta": "{speed}/s · 剩餘 {eta}",
        "wizard.done": "SeedVR2 安裝完成，煙霧測試通過。",
        "wizard.failed": "安裝失敗：{msg}",
        "wizard.cancelled": "安裝已取消。",
        "wizard.confirm_uninstall": "確定要移除 SeedVR2 嗎？將刪除 {size}。",
        "wizard.uninstalled": "已移除 SeedVR2，釋放 {size}。",
        "wizard.smoke_failed": "煙霧測試失敗，未產生輸出。",
    },
    "en": {
        "app.title": "Citrine Photo — Photo Enlarge & Restore",
        "app.subtitle": "AI photo upscaling · deblur · sharpen",
        "drop.hint": "Drop photos here",
        "drop.sub": "or click to choose files / a folder (batch)",
        "drop.formats": "Supports JPG · PNG · WebP · TIFF · BMP · HEIC",
        "drop.browse": "Choose files…",
        "drop.browse_folder": "Choose folder…",
        "engine.label": "Engine",
        "engine.auto": "Auto",
        "engine.fast": "Fast",
        "engine.fast.sub": "Real-ESRGAN",
        "engine.pro": "Pro",
        "engine.pro.sub": "SeedVR2",
        "engine.pro.unavailable": "Requires NVIDIA GPU (20xx–50xx) with SeedVR2 installed",
        "engine.pro.not_installed": "SeedVR2 not installed — install it in Settings",
        "target.label": "Output size",
        "target.custom": "Custom",
        "target.predicted": "Predicted output: {w} × {h} ({mp} MP)",
        "target.mp": "{mp} MP",
        "opt.title": "Options",
        "opt.model": "Model",
        "opt.model.photo": "Photo",
        "opt.model.anime": "Anime",
        "opt.face_restore": "Face restore (GFPGAN)",
        "opt.seed": "Seed",
        "opt.seed.fixed": "Fixed",
        "opt.seed.random": "Random",
        "opt.pro_model": "Model",
        "opt.low_vram": "Low VRAM mode",
        "opt.format": "Output format",
        "opt.quality": "Quality",
        "opt.keep_exif": "Keep EXIF",
        "preview.title": "Preview",
        "preview.empty": "Compare before/after here once processing finishes",
        "preview.before": "Before",
        "preview.after": "After",
        "preview.fit": "Fit",
        "preview.actual": "100%",
        "batch.title": "Queue",
        "batch.empty": "No photos added yet",
        "action.start": "Start",
        "action.cancel": "Cancel",
        "action.clear": "Clear queue",
        "action.regen": "Regenerate",
        "action.regen.tip": "Re-run every photo in the queue with the current settings — no need to re-add files. Outputs get a new numbered name and never overwrite.",
        "status.waiting": "Waiting",
        "status.processing": "Processing {pct}%",
        "status.done": "Done",
        "status.failed": "Failed",
        "statusbar.gpu": "GPU: {gpu}",
        "statusbar.gpu.none": "GPU: none detected (CPU mode)",
        "statusbar.engine": "Engine: {engine}",
        "statusbar.ready": "Ready",
        "statusbar.elapsed": "Elapsed {sec}s",
        "settings.title": "Settings",
        "settings.language": "Language",
        "settings.data_dir": "Data folder",
        "settings.output_dir": "Default output folder",
        "settings.engine_mgmt": "Engine management",
        "settings.install_seedvr2": "Install SeedVR2",
        "settings.uninstall_seedvr2": "Uninstall SeedVR2",
        "settings.open_after": "Open output folder when done",
        "settings.view_log": "View log file",
        "settings.browse": "Browse…",
        "settings.installed": "Installed ({size})",
        "settings.not_installed": "Not installed",
        "settings.save": "Save",
        "settings.cancel": "Cancel",
        "err.oom.title": "CUDA out of memory",
        "err.oom.body": "The GPU ran out of memory. You can:",
        "err.oom.opt_3b": "Switch to the 3B model",
        "err.oom.opt_mp": "Lower the target size",
        "err.oom.opt_lowvram": "Enable low-VRAM mode",
        "err.oom.opt_fast": "Use the Fast engine",
        "err.crash.title": "Engine error",
        "err.crash.open_log": "Open log file",
        "err.no_engine": "Real-ESRGAN executable not found — check that the engine is installed.",
        "common.close": "Close",
        "common.ok": "OK",
        # install wizard (SeedVR2, Phase 4)
        "wizard.title": "Install SeedVR2 Pro engine",
        "wizard.intro": "SeedVR2 downloads ~8–9 GB (PyTorch cu128, embedded Python, model weights). You can cancel anytime; interrupted downloads resume.",
        "wizard.model": "Model",
        "wizard.model.rec": " (recommended)",
        "wizard.disk_required": "Space required: ~{size}",
        "wizard.disk_available": "Space available: {size}",
        "wizard.insufficient_disk": "Not enough disk space — free some space and retry.",
        "wizard.start": "Start install",
        "wizard.cancel": "Cancel",
        "wizard.close": "Close",
        "wizard.step": "Step {n}/{total}: {name}",
        "wizard.step.python": "Download & configure embedded Python",
        "wizard.step.pip": "Install PyTorch (cu128) + dependencies",
        "wizard.step.models": "Download model weights",
        "wizard.step.extract": "Extract engine code",
        "wizard.step.vendor": "Download SeedVR2 inference code + deps",
        "wizard.step.smoke": "Smoke test",
        "wizard.eta": "{speed}/s · {eta} left",
        "wizard.done": "SeedVR2 installed — smoke test passed.",
        "wizard.failed": "Install failed: {msg}",
        "wizard.cancelled": "Install cancelled.",
        "wizard.confirm_uninstall": "Remove SeedVR2? This deletes {size}.",
        "wizard.uninstalled": "SeedVR2 removed — freed {size}.",
        "wizard.smoke_failed": "Smoke test failed — no output produced.",
    },
}


class Translator:
    def __init__(self, lang: str = "zh-Hant"):
        self.set_language(lang)

    def set_language(self, lang: str) -> None:
        self.lang = lang if lang in LOCALES else "zh-Hant"
        self._table = LOCALES[self.lang]

    def tr(self, key: str, **kwargs) -> str:
        text = self._table.get(key) or LOCALES["en"].get(key, key)
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, IndexError):
                return text
        return text


# Module-level singleton; the app swaps its language.
_TR = Translator()


def set_language(lang: str) -> None:
    _TR.set_language(lang)


def current_language() -> str:
    return _TR.lang


def tr(key: str, **kwargs) -> str:
    return _TR.tr(key, **kwargs)
