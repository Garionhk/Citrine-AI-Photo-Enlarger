"""Resumable HTTP downloader with SHA256 verification (spec §2, §6.2).

Supports interruption/resume via HTTP Range, reports speed/ETA through a
callback, and can be cancelled cooperatively.
"""
from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests

log = logging.getLogger(__name__)


@dataclass
class Progress:
    downloaded: int
    total: int
    speed_bps: float

    @property
    def percent(self) -> float:
        return 100.0 * self.downloaded / self.total if self.total else 0.0

    @property
    def eta_sec(self) -> float:
        remaining = self.total - self.downloaded
        return remaining / self.speed_bps if self.speed_bps > 0 else 0.0


ProgressCb = Callable[[Progress], None]
CancelCb = Callable[[], bool]


def _sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def download(
    url: str,
    dest: Path,
    sha256: str | None = None,
    on_progress: ProgressCb | None = None,
    should_cancel: CancelCb = lambda: False,
    chunk_size: int = 1 << 20,
    timeout: int = 30,
) -> Path:
    """Download `url` to `dest`, resuming a partial `.part` file if present.

    Raises on network failure or SHA256 mismatch. Returns the final path.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")

    # already downloaded? (dest only appears after an atomic .part -> dest rename)
    if dest.exists() and not part.exists():
        if not sha256:
            log.info("Already present (no hash to verify): %s", dest.name)
            return dest
        if _sha256(dest) == sha256:
            log.info("Already present & verified: %s", dest.name)
            return dest
        log.warning("SHA mismatch on existing %s — re-downloading", dest.name)
        dest.unlink()

    resume_from = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={resume_from}-"} if resume_from else {}

    with requests.get(url, headers=headers, stream=True, timeout=timeout) as r:
        # server may ignore Range (200) → restart
        if resume_from and r.status_code == 200:
            resume_from = 0
            part.unlink(missing_ok=True)
        r.raise_for_status()

        total = int(r.headers.get("Content-Length", 0)) + resume_from
        mode = "ab" if resume_from else "wb"
        downloaded = resume_from
        t0 = time.time()
        last = t0
        with open(part, mode) as f:
            for block in r.iter_content(chunk_size=chunk_size):
                if should_cancel():
                    raise InterruptedError("download cancelled")
                if not block:
                    continue
                f.write(block)
                downloaded += len(block)
                now = time.time()
                if on_progress and (now - last) >= 0.2:
                    speed = downloaded / (now - t0) if now > t0 else 0.0
                    on_progress(Progress(downloaded, total, speed))
                    last = now

    if sha256:
        actual = _sha256(part)
        if actual.lower() != sha256.lower():
            part.unlink(missing_ok=True)
            raise ValueError(f"SHA256 mismatch for {dest.name}: {actual} != {sha256}")

    part.replace(dest)
    log.info("Downloaded %s (%d bytes)", dest.name, dest.stat().st_size)
    return dest
