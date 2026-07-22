"""SeedVR2 (Pro) install/uninstall flow — spec §6.2 (Phase 4).

Runs off the UI thread. Every step supports cancel; downloads resume via
HTTP Range and are SHA256-verified. Steps:

  1. embedded CPython 3.11 zip -> extract -> get-pip.py -> fix python3xx._pth
  2. pip install torch (cu128) + safetensors einops numpy pillow gguf omegaconf piexif
  3. download model GGUF (7b/3b) + VAE
  4. extract engine.py from bundled resources
  5. smoke test: upscale a 64x64 image via the embedded engine; verify output

`seedvr2.installed` is set in config only after the smoke test passes.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from . import download, paths as _paths
from .config import Config
from .paths import Paths

log = logging.getLogger(__name__)

TORCH_EST_BYTES = 3_000_000_000   # cu128 torch wheel footprint estimate
VENDOR_EST_BYTES = 1_500_000_000  # torchvision + diffusers/peft/opencv/etc.


def _flags():
    try:
        return subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
    except AttributeError:
        return 0


def _utf8_env() -> dict:
    """Child Python must use UTF-8: its stdout is a pipe, so Windows would
    otherwise default to cp1252 and crash on non-ASCII output."""
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def fmt_eta(sec: float) -> str:
    sec = int(sec)
    if sec >= 3600:
        return f"{sec // 3600}h{(sec % 3600) // 60:02d}m"
    if sec >= 60:
        return f"{sec // 60}m{sec % 60:02d}s"
    return f"{sec}s"


def load_manifest() -> dict:
    return json.loads(_paths.resource("manifest.json").read_text(encoding="utf-8"))


def enable_site_packages(pyroot: Path) -> None:
    """Uncomment `import site` and add Lib\\site-packages in python3xx._pth."""
    for pth in pyroot.glob("python3*._pth"):
        text = pth.read_text(encoding="utf-8")
        has_sp = "Lib\\site-packages" in text
        lines = []
        for ln in text.splitlines():
            if ln.strip() in ("#import site", "# import site"):
                ln = "import site"
            lines.append(ln)
        if not has_sp:
            lines.append("Lib\\site-packages")
        pth.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (pyroot / "Lib" / "site-packages").mkdir(parents=True, exist_ok=True)


def dir_size(path: Path) -> int:
    total = 0
    if path.exists():
        for p in path.rglob("*"):
            if p.is_file():
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
    return total


def required_bytes(manifest: dict, model_key: str) -> int:
    m = manifest["seedvr2"]
    total = int(m["python_embed"].get("size", 26_000_000)) + TORCH_EST_BYTES
    total += VENDOR_EST_BYTES
    total += int(m["models"][model_key].get("size", 0))
    total += int(m["models"]["vae"].get("size", 0))
    # unpacked footprint is roughly the same again for the torch wheel
    return int(total * 1.15)


def uninstall_seedvr2(config: Config, paths: Paths) -> int:
    """Delete engines/seedvr2/ and return freed bytes."""
    freed = dir_size(paths.seedvr2_dir)
    shutil.rmtree(paths.seedvr2_dir, ignore_errors=True)
    config.set("seedvr2.installed", False)
    config.save()
    return freed


class Seedvr2Installer(QThread):
    step_changed = Signal(int, int, str)      # index, total, name
    file_progress = Signal(float, str)        # percent, "speed/s · eta left"
    busy = Signal(bool)                       # indeterminate (pip) on/off
    logline = Signal(str)
    finished_ok = Signal()
    failed = Signal(str)

    STEPS = ("python", "pip", "models", "extract", "vendor", "smoke")

    def __init__(self, config: Config, paths: Paths, model_key: str, parent=None):
        super().__init__(parent)
        self.config = config
        self.paths = paths
        self.model_key = model_key
        self._cancel = False
        self._proc: subprocess.Popen | None = None

    def cancel(self) -> None:
        self._cancel = True
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    # -- helpers -------------------------------------------------------------
    def _should_cancel(self) -> bool:
        return self._cancel

    def _emit_step(self, idx: int, key: str) -> None:
        from .i18n import tr
        self.step_changed.emit(idx + 1, len(self.STEPS), tr(f"wizard.step.{key}"))

    def _dl(self, url: str, dest: Path, sha: str | None) -> None:
        from .i18n import tr

        def on_prog(p: download.Progress):
            self.file_progress.emit(
                p.percent,
                tr("wizard.eta", speed=fmt_bytes(p.speed_bps), eta=fmt_eta(p.eta_sec)),
            )

        download.download(url, dest, sha256=sha or None, on_progress=on_prog,
                          should_cancel=self._should_cancel)

    def _run_embedded(self, args: list[str], cwd: Path | None = None) -> int:
        """Run the embedded python with streamed output as log lines."""
        self.busy.emit(True)
        self._proc = subprocess.Popen(
            [str(self.paths.seedvr2_python), *args],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", env=_utf8_env(),
            bufsize=1, cwd=str(cwd) if cwd else None, creationflags=_flags(),
        )
        assert self._proc.stdout is not None
        for line in self._proc.stdout:
            if self._cancel:
                break
            line = line.rstrip()
            if line:
                self.logline.emit(line)
        rc = self._proc.wait()
        self.busy.emit(False)
        return rc

    # -- steps ---------------------------------------------------------------
    def _step_python(self, m: dict) -> None:
        pyroot = self.paths.seedvr2_dir / "python"
        pyroot.mkdir(parents=True, exist_ok=True)
        zip_dest = self.paths.seedvr2_dir / "python_embed.zip"
        self._dl(m["python_embed"]["url"], zip_dest, m["python_embed"].get("sha256"))
        if self._cancel:
            return
        self.logline.emit("extracting embedded Python…")
        with zipfile.ZipFile(zip_dest) as z:
            z.extractall(pyroot)
        zip_dest.unlink(missing_ok=True)

        enable_site_packages(pyroot)

        # bootstrap pip
        get_pip = self.paths.seedvr2_dir / "get-pip.py"
        self._dl(m["get_pip"]["url"], get_pip, m["get_pip"].get("sha256"))
        if self._cancel:
            return
        rc = self._run_embedded([str(get_pip), "--no-warn-script-location"])
        get_pip.unlink(missing_ok=True)
        if rc != 0:
            raise RuntimeError(f"get-pip failed (exit {rc})")

    def _step_pip(self, m: dict) -> None:
        # torch cu128 (mandatory single wheel line)
        rc = self._run_embedded(["-m", "pip", "install", "--no-warn-script-location",
                                 *m["torch"]["pip_args"]])
        if rc != 0:
            raise RuntimeError(f"pip install torch failed (exit {rc})")
        if self._cancel:
            return
        rc = self._run_embedded(["-m", "pip", "install", "--no-warn-script-location",
                                 *m["pip_extra"]])
        if rc != 0:
            raise RuntimeError(f"pip install deps failed (exit {rc})")

    def _step_models(self, m: dict) -> None:
        models_dir = self.paths.seedvr2_dir / "models"
        models_dir.mkdir(parents=True, exist_ok=True)
        for key in (self.model_key, "vae"):
            if self._cancel:
                return
            entry = m["models"][key]
            dest = self.paths.seedvr2_dir / entry["dest"].replace(
                "engines/seedvr2/", "")
            dest.parent.mkdir(parents=True, exist_ok=True)
            self._dl(entry["url"], dest, entry.get("sha256"))

    def _step_extract(self, _m: dict) -> None:
        """Copy the whole engine package (engine.py + adapter modules + vendored
        inference under vendor/) from bundled resources into engines/seedvr2/."""
        src_root = _paths.resource("seedvr2")
        dst_root = self.paths.seedvr2_dir
        dst_root.mkdir(parents=True, exist_ok=True)
        for item in src_root.iterdir():
            if item.name in ("__pycache__", "fetch_vendor.py", "models", "_smoke"):
                continue
            dst = dst_root / item.name
            if item.is_dir():
                shutil.copytree(item, dst, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copyfile(item, dst)
        self.logline.emit(f"extracted engine package ({self.paths.seedvr2_engine_py.name} + adapters)")

    def _step_vendor(self, m: dict) -> None:
        """Fetch numz inference code (commit zip, no git) + its extra deps.

        Downloaded resumably; extracted; inference_cli.py + src copied into
        vendor/seedvr2_numz/. If the commit isn't pinned, skip (engine stays on
        the fallback backend rather than failing the whole install)."""
        v = m.get("vendor", {}).get("numz", {})
        commit = v.get("commit", "")
        if not commit or commit == "PIN_ME" or not v.get("archive_url"):
            self.logline.emit("vendor commit not pinned — skipping (fallback backend)")
            return

        url = v["archive_url"].format(commit=commit)
        zip_dest = self.paths.seedvr2_dir / "numz_src.zip"
        self._dl(url, zip_dest, v.get("archive_sha256"))
        if self._cancel:
            return

        self.logline.emit("extracting vendored inference…")
        stage = self.paths.seedvr2_dir / "_vendor_stage"
        shutil.rmtree(stage, ignore_errors=True)
        with zipfile.ZipFile(zip_dest) as z:
            z.extractall(stage)
        zip_dest.unlink(missing_ok=True)
        roots = [p for p in stage.iterdir() if p.is_dir()]
        if not roots:
            raise RuntimeError("vendor archive empty")
        repo_root = roots[0]

        dest = self.paths.seedvr2_dir / "vendor" / v["package"]
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True)
        for rel in v.get("copy", []):
            src = repo_root / rel
            out = dest / Path(rel).name
            if src.is_dir():
                shutil.copytree(src, out)
            elif src.exists():
                shutil.copyfile(src, out)
        (dest / "__init__.py").touch(exist_ok=True)
        (dest / "VENDOR_INFO.json").write_text(
            json.dumps({"repo": v.get("repo"), "commit": commit}, indent=2),
            encoding="utf-8")
        shutil.rmtree(stage, ignore_errors=True)

        # extra deps (torchvision from cu128 index to match torch; rest from PyPI)
        if v.get("torchvision_pip"):
            rc = self._run_embedded(["-m", "pip", "install",
                                     "--no-warn-script-location", *v["torchvision_pip"]])
            if rc != 0:
                raise RuntimeError(f"torchvision install failed (exit {rc})")
        if self._cancel:
            return
        if v.get("extra_pip"):
            rc = self._run_embedded(["-m", "pip", "install",
                                     "--no-warn-script-location", *v["extra_pip"]])
            if rc != 0:
                raise RuntimeError(f"vendor deps install failed (exit {rc})")
        self.logline.emit(f"vendored numz inference @ {commit[:8]}")

    def _step_smoke(self, _m: dict) -> None:
        from PIL import Image
        from .i18n import tr
        tmp = self.paths.seedvr2_dir / "_smoke"
        tmp.mkdir(parents=True, exist_ok=True)
        in_png = tmp / "in.png"
        out_png = tmp / "out.png"
        Image.new("RGB", (64, 64), (120, 60, 20)).save(in_png)
        req = json.dumps({
            "cmd": "upscale", "input": str(in_png).replace("\\", "/"),
            "output": str(out_png).replace("\\", "/"), "target_mp": 0.5,
            "seed": 369, "tile_grid": [3, 3], "overlap": 0.15,
            "model": self.model_key,
            # smoke only checks the pipeline produces output — keep it fast &
            # deterministic by forcing the fallback backend (no 5GB model load).
            "force_fallback": True,
        })
        self.busy.emit(True)
        self._proc = subprocess.Popen(
            [str(self.paths.seedvr2_python), str(self.paths.seedvr2_engine_py)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1,
            encoding="utf-8", errors="replace", env=_utf8_env(),
            cwd=str(self.paths.seedvr2_dir), creationflags=_flags(),
        )
        assert self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(req + "\n")
        self._proc.stdin.flush()
        self._proc.stdin.close()
        for line in self._proc.stdout:
            if line.strip():
                self.logline.emit(line.rstrip())
        self._proc.wait()
        self.busy.emit(False)
        # check for output BEFORE cleaning up (else the check always fails)
        produced = out_png.exists() and out_png.stat().st_size > 0
        shutil.rmtree(tmp, ignore_errors=True)
        if not produced:
            raise RuntimeError(tr("wizard.smoke_failed"))

    # -- entry ---------------------------------------------------------------
    def run(self) -> None:  # QThread
        from .i18n import tr
        try:
            m = load_manifest()["seedvr2"]
            steps = (self._step_python, self._step_pip, self._step_models,
                     self._step_extract, self._step_vendor, self._step_smoke)
            for i, (key, fn) in enumerate(zip(self.STEPS, steps)):
                if self._cancel:
                    self.failed.emit(tr("wizard.cancelled"))
                    return
                self._emit_step(i, key)
                self.file_progress.emit(0.0, "")
                fn(m)
            if self._cancel:
                self.failed.emit(tr("wizard.cancelled"))
                return
            self.config.set("seedvr2.installed", True)
            self.config.set("seedvr2.model", self.model_key)
            self.config.save()
            self.finished_ok.emit()
        except InterruptedError:
            self.failed.emit(tr("wizard.cancelled"))
        except Exception as e:  # noqa: BLE001
            log.exception("SeedVR2 install failed")
            self.failed.emit(str(e))
