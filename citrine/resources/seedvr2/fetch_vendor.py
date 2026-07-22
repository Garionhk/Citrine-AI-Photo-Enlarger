"""Phase-0 spike automation: fetch & vendor the SeedVR2 inference code.

Downloads a *pinned commit zip* of the upstream repo (no git required) and
copies only its core inference subtree into `vendor/`, stripping ComfyUI
coupling. The in-app installer does the same via installer._step_vendor; this
script is for running the spike standalone at dev time.

    python fetch_vendor.py            # numz node (default)

Pins live in ../manifest.json under "seedvr2.vendor".
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor"
MANIFEST = HERE.parent / "manifest.json"


def _pins() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["seedvr2"]["vendor"]


def fetch(which: str) -> None:
    pins = _pins()
    if which not in pins:
        sys.exit(f"unknown vendor '{which}'; options: {list(pins)}")
    spec = pins[which]
    commit = spec.get("commit", "")
    if not commit or commit == "PIN_ME":
        sys.exit(f"{which}: commit not pinned in manifest.json")
    url = spec["archive_url"].format(commit=commit)
    dest = VENDOR / spec["package"]
    print(f"Vendoring {which}: {url}")

    with urllib.request.urlopen(url) as r:  # noqa: S310 (pinned GitHub URL)
        data = r.read()
    print(f"  downloaded {len(data)/1e6:.1f} MB, extracting…")

    with zipfile.ZipFile(io.BytesIO(data)) as z:
        stage = VENDOR / "_stage"
        shutil.rmtree(stage, ignore_errors=True)
        z.extractall(stage)
    repo_root = next(p for p in (VENDOR / "_stage").iterdir() if p.is_dir())

    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    for rel in spec["copy"]:
        src = repo_root / rel
        out = dest / Path(rel).name
        if src.is_dir():
            shutil.copytree(src, out)
        elif src.exists():
            shutil.copyfile(src, out)
    (dest / "__init__.py").touch(exist_ok=True)
    (dest / "VENDOR_INFO.json").write_text(
        json.dumps({"repo": spec["repo"], "commit": commit}, indent=2),
        encoding="utf-8")
    shutil.rmtree(VENDOR / "_stage", ignore_errors=True)

    print(f"Done -> {dest}")
    print("Install the extra deps (see manifest seedvr2.vendor.numz.extra_pip + "
          "torchvision_pip), then run the spike on one image.")


if __name__ == "__main__":
    fetch(sys.argv[1] if len(sys.argv) > 1 else "numz")
