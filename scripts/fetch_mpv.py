"""Download the mpv binary into ``bin/``.

mpv is the audio backend. It is not committed to git (121 MB); this script is
idempotent and is called by dev.bat and deploy.bat when the binary is missing.

Requires Windows' built-in ``tar`` (bsdtar), which can extract 7-Zip archives.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

API_URL = "https://api.github.com/repos/shinchiro/mpv-winbuild-cmake/releases/latest"
PINNED_URL = (
    "https://github.com/shinchiro/mpv-winbuild-cmake/releases/download/20261111/"
    "mpv-x86_64-20261111-git-bcde6b93cc.7z"
)
MIN_SIZE = 20_000_000


def log(message: str) -> None:
    print(f"[mpv] {message}", flush=True)


def resolve_asset() -> tuple[str, str]:
    try:
        with urllib.request.urlopen(API_URL, timeout=20) as response:
            release = json.load(response)
        for asset in release.get("assets", []):
            name = asset.get("name", "")
            if name.startswith("mpv-x86_64-") and name.endswith(".7z") and "-v3" not in name:
                return str(asset["browser_download_url"]), name
    except Exception as exc:  # noqa: BLE001 - fall back to the pinned build
        log(f"GitHub API unavailable ({exc}), using the pinned build")
    return PINNED_URL, PINNED_URL.rsplit("/", 1)[-1]


def download(url: str, destination: Path) -> None:
    log(f"downloading {url.rsplit('/', 1)[-1]}")
    with urllib.request.urlopen(url, timeout=120) as response, destination.open("wb") as handle:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while chunk := response.read(1 << 20):
            handle.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r[mpv] {done / total:5.1%} of {total // (1 << 20)} MiB", end="", flush=True)
    print()


def extract(archive: Path, target: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="diora-mpv-") as tmp:
        log("extracting")
        completed = subprocess.run(
            ["tar", "-xf", str(archive), "-C", tmp],
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                "Extraction failed. Install 7-Zip and extract mpv.exe into bin/ manually.\n"
                + (completed.stderr or "")
            )
        candidates = sorted(Path(tmp).rglob("mpv.exe"))
        if not candidates:
            raise RuntimeError("mpv.exe was not found in the archive")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(candidates[0], target)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    target = root / "bin" / "mpv.exe"
    if target.is_file() and target.stat().st_size > MIN_SIZE:
        log(f"already present: {target}")
        return 0

    url, name = resolve_asset()
    with tempfile.TemporaryDirectory(prefix="diora-download-") as tmp:
        archive = Path(tmp) / name
        try:
            download(url, archive)
            if archive.stat().st_size < MIN_SIZE:
                raise RuntimeError("Downloaded file is too small; aborting")
            extract(archive, target)
        except Exception as exc:  # noqa: BLE001
            print(f"[mpv] ERROR: {exc}", file=sys.stderr)
            return 1

    version = subprocess.run([str(target), "--version"], capture_output=True, text=True, timeout=20)
    first_line = (version.stdout or version.stderr).splitlines()[0] if (version.stdout or version.stderr) else "unknown"
    log(f"installed: {first_line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
