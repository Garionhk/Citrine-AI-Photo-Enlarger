#!/usr/bin/env python3
"""Build a portable Citrine Photo distribution (runs on any NVIDIA PC).

Produces `dist/CitrinePhoto/`:

    CitrinePhoto.exe
    _internal/                        PySide6 + app code (no torch)
    data/
      config.json                     clean: no absolute paths, engine pre-installed
      engines/
        realesrgan/                   Fast engine (ncnn-vulkan)
        seedvr2/                      Pro engine: embedded python + torch cu128
          python/  models/  vendor/  engine.py  seedvr2_infer.py  …

The target PC needs only an NVIDIA driver (>= ~570 for cu128) — the CUDA runtime
ships inside the embedded env's torch wheels. No Python, no CUDA toolkit.

One-dir, never one-file: a one-file build would re-extract ~11GB to %TEMP% on
every launch (and the spec rules out bundling torch into the exe).

Usage:
    python build_portable.py                 # build the folder
    python build_portable.py --zip           # also produce the distributable zip
    python build_portable.py --skip-exe      # reuse an existing dist exe
    python build_portable.py --no-prune      # keep torch dev files (bigger)
"""
from __future__ import annotations

import argparse
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist" / "CitrinePhoto"
SRC_DATA = ROOT / "data"
RESOURCES = ROOT / "citrine" / "resources"

# pruned from the copied embedded env (dev-only; not used at runtime)
PRUNE_DIRS = ["python/Lib/site-packages/torch/test",
              "python/Lib/site-packages/torch/include",
              "_smoke", "_vendor_stage"]
PRUNE_GLOBS = ["python/Lib/site-packages/torch/lib/*.lib",
               "models/.validation_cache.json"]

PORTABLE_CONFIG = {
    "language": "zh-Hant",
    "output_dir": "",          # empty => data/output next to the exe
    "data_dir": "",            # empty => data/ next to the exe
    "output_format": "png",
    "jpeg_quality": 95,
    "keep_exif": True,
    "engine_mode": "auto",
    "target_mp": 16.0,
    "seed": 369,
    "seed_fixed": True,
    "open_output_after": True,
    # both models ship; app auto-picks by VRAM until the user pins one
    "seedvr2": {"installed": True, "model": "7b_q4", "low_vram": False,
                "auto_model": True},
    "ncnn": {"model": "realesrgan-x4plus", "face_restore": False},
    "window": {"geometry": ""},
}


def human(n: float) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.2f} {u}"
        n /= 1024
    return f"{n:.2f} GB"


def dir_size(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


# ---------------------------------------------------------------- steps
def ensure_icons() -> None:
    """Regenerate icon.ico / icon.png from icon.png so the exe embeds it."""
    master = ROOT / "icon.png"
    if not master.exists():
        print("  no icon.png at repo root — building without a custom icon")
        return
    import make_icons
    make_icons.build_all()


def ensure_realesrgan() -> None:
    """Fast engine binaries — download+extract into data/engines/realesrgan."""
    dest = SRC_DATA / "engines" / "realesrgan"
    if (dest / "realesrgan-ncnn-vulkan.exe").exists():
        print("  realesrgan already present")
        return
    manifest = json.loads((RESOURCES / "manifest.json").read_text(encoding="utf-8"))
    url = manifest["ncnn"]["realesrgan"]["url"]
    print(f"  downloading {url}")
    with urllib.request.urlopen(url) as r:  # noqa: S310 (pinned release URL)
        data = r.read()
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            z.extractall(td)
        stage = Path(td)
        inner = [p for p in stage.iterdir()]
        # some releases nest everything in one folder
        if len(inner) == 1 and inner[0].is_dir():
            stage = inner[0]
        for item in stage.iterdir():
            target = dest / item.name
            if item.is_dir():
                shutil.copytree(item, target, dirs_exist_ok=True)
            else:
                shutil.copyfile(item, target)
    print(f"  realesrgan -> {dest} ({human(dir_size(dest))})")


def build_exe() -> None:
    """Build into a staging distpath, then copy exe+_internal into DIST.

    PyInstaller's --noconfirm wipes its output folder. Building straight into
    dist/CitrinePhoto would therefore delete the 11GB data/ tree every run, so
    stage it and copy only the exe payload across.
    """
    stage = ROOT / "dist" / "_exe"
    print("  running PyInstaller (one-dir, staged)…")
    r = subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm",
                        "--distpath", str(stage),
                        "--workpath", str(ROOT / "build"),
                        str(ROOT / "citrine_portable.spec")],
                       cwd=str(ROOT), capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-3000:]); print(r.stderr[-3000:])
        raise SystemExit("PyInstaller failed")

    built = stage / "CitrinePhoto"
    if not (built / "CitrinePhoto.exe").exists():
        raise SystemExit(f"expected {built / 'CitrinePhoto.exe'}")
    DIST.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(DIST / "_internal", ignore_errors=True)   # never touches data/
    for item in built.iterdir():
        dst = DIST / item.name
        if item.is_dir():
            shutil.copytree(item, dst, dirs_exist_ok=True)
        else:
            shutil.copyfile(item, dst)
    shutil.rmtree(stage, ignore_errors=True)
    exe = DIST / "CitrinePhoto.exe"
    print(f"  exe -> {exe} ({human(exe.stat().st_size)})")


def assemble(skip_engines: bool = False) -> None:
    """Copy the engines into dist/CitrinePhoto/data/engines/."""
    dst_engines = DIST / "data" / "engines"
    dst_engines.mkdir(parents=True, exist_ok=True)

    for name in ("realesrgan", "seedvr2"):
        src = SRC_DATA / "engines" / name
        if not src.exists():
            print(f"  skip {name} (not installed)")
            continue
        dst = dst_engines / name
        if skip_engines and dst.exists():
            print(f"  reusing existing {name} ({human(dir_size(dst))})")
            continue
        print(f"  copying {name} ({human(dir_size(src))})…")
        t0 = time.time()
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst, symlinks=False,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        print(f"    done in {time.time()-t0:.0f}s")

    # refresh the engine adapters straight from source resources
    sv = dst_engines / "seedvr2"
    if sv.exists():
        for item in (RESOURCES / "seedvr2").iterdir():
            if item.name in ("__pycache__", "fetch_vendor.py", "models", "vendor"):
                continue
            if item.is_file():
                shutil.copyfile(item, sv / item.name)
        print("  refreshed engine adapters from citrine/resources/seedvr2")


def prune() -> None:
    sv = DIST / "data" / "engines" / "seedvr2"
    if not sv.exists():
        return
    before = dir_size(sv)
    for rel in PRUNE_DIRS:
        shutil.rmtree(sv / rel, ignore_errors=True)
    for pat in PRUNE_GLOBS:
        for f in sv.glob(pat):
            f.unlink(missing_ok=True)
    for pyc in sv.rglob("__pycache__"):
        shutil.rmtree(pyc, ignore_errors=True)
    after = dir_size(sv)
    print(f"  pruned {human(before - after)} (torch dev files, caches)")


def write_config() -> None:
    cfg = DIST / "data" / "config.json"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(PORTABLE_CONFIG, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    (DIST / "data" / "output").mkdir(exist_ok=True)
    print(f"  wrote clean {cfg.name} (no absolute paths, engine pre-installed)")


def make_zip() -> None:
    out = ROOT / "dist" / "CitrinePhoto-portable.zip"
    print(f"  zipping -> {out} (this takes a while; weights barely compress)")
    t0 = time.time()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for f in DIST.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(DIST.parent))
    print(f"  zip {human(out.stat().st_size)} in {time.time()-t0:.0f}s")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", action="store_true", help="also build the zip")
    ap.add_argument("--only-zip", action="store_true",
                    help="zip an already-built dist/CitrinePhoto (no re-copy)")
    ap.add_argument("--skip-exe", action="store_true")
    ap.add_argument("--skip-engines", action="store_true",
                    help="reuse the engines already copied into dist (fast rebuild)")
    ap.add_argument("--no-prune", action="store_true")
    args = ap.parse_args()

    if args.only_zip:
        if not DIST.exists():
            raise SystemExit(f"{DIST} not built yet")
        make_zip()
        return

    print("== 0. Icons ==");                     ensure_icons()
    print("== 1. Fast engine (realesrgan) ==");  ensure_realesrgan()
    if not args.skip_exe:
        print("== 2. GUI exe ==");               build_exe()
    print("== 3. Assemble engines ==");          assemble(args.skip_engines)
    if not args.no_prune:
        print("== 4. Prune ==");                 prune()
    print("== 5. Portable config ==");           write_config()
    if args.zip:
        print("== 6. Zip ==");                   make_zip()

    print(f"\nPortable build: {DIST}  ({human(dir_size(DIST))})")


if __name__ == "__main__":
    main()
