"""Opt-in bounded local English OCR; no network, no disk fallback."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RENDERER = Path("/usr/bin/pdftoppm")
ENGINE = Path("/usr/bin/tesseract")
RAM_DIR = Path("/dev/shm")
MAX_OCR_PAGES = 4


def available() -> bool:
    if not sys.platform.startswith("linux") or not RAM_DIR.is_dir():
        return False
    try:
        mounts = Path("/proc/self/mountinfo").read_text().splitlines()
        in_memory = any(line.split(" - ", 1)[0].split()[4] == str(RAM_DIR)
                        and line.split(" - ", 1)[1].split()[0] == "tmpfs" for line in mounts)
    except (OSError, ValueError, IndexError):
        return False
    return in_memory and all(os.access(path, os.X_OK) for path in (RENDERER, ENGINE))


class LocalOCR:
    """One worker per upload; its parent owns and cleans the private RAM directory."""

    def __init__(self, raw: bytes, directory: Path):
        if not available() or directory.parent != RAM_DIR or not directory.is_dir():
            raise ValueError("Local OCR is unavailable.")
        self.directory = directory
        self.source = directory / "brief.pdf"
        self.source.write_bytes(raw)
        self.attempted = 0

    def page(self, number: int) -> str:
        if self.attempted >= MAX_OCR_PAGES:
            return ""
        self.attempted += 1
        prefix = self.directory / "scan"
        raster = prefix.with_suffix(".png")
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "1",
               "HOME": str(self.directory), "TMPDIR": str(self.directory)}
        try:
            subprocess.run([str(RENDERER), "-f", str(number), "-l", str(number),
                            "-singlefile", "-scale-to", "1800", "-gray", "-png",
                            str(self.source), str(prefix)], check=True, timeout=6,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
            if not raster.is_file() or raster.stat().st_size > 8_000_000:
                return ""
            completed = subprocess.run([str(ENGINE), str(raster), "stdout", "-l", "eng", "--psm", "3"],
                                       check=True, timeout=6, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, env=env)
            text = completed.stdout.decode("utf-8").strip()
            return text if len(text) <= 80_000 else ""
        except (OSError, subprocess.SubprocessError, UnicodeError):
            return ""
        finally:
            raster.unlink(missing_ok=True)
