"""Download ffmpeg into ``bin/``.

Diora needs ffmpeg to save a YouTube track: yt-dlp converts the audio to MP3
and merges the video streams into an MP4. Like mpv, the binary is not committed
to git; this script is idempotent and is called by dev.bat and deploy.bat when
``bin/ffmpeg.exe`` is missing.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
MIN_SIZE = 30_000_000


def log(message: str) -> None:
    print(f"[ffmpeg] {message}", flush=True)


def download(url: str, destination: Path) -> None:
    log(f"downloading {url.rsplit('/', 1)[-1]}")
    with urllib.request.urlopen(url, timeout=120) as response, destination.open("wb") as handle:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while chunk := response.read(1 << 20):
            handle.write(chunk)
            done += len(chunk)
            if total:
                print(
                    f"\r[ffmpeg] {done / total:5.1%} of {total // (1 << 20)} MiB",
                    end="",
                    flush=True,
                )
    print()


def extract(archive: Path, target: Path) -> None:
    log("extracting")
    with tempfile.TemporaryDirectory(prefix="diora-ffmpeg-") as tmp:
        with zipfile.ZipFile(archive) as bundle:
            members = [
                name
                for name in bundle.namelist()
                if name.replace("\\", "/").split("/")[-1].lower() in ("ffmpeg.exe", "ffprobe.exe")
            ]
            if not any(name.lower().endswith("ffmpeg.exe") for name in members):
                raise RuntimeError("ffmpeg.exe was not found in the archive")
            for name in members:
                bundle.extract(name, tmp)
                source = Path(tmp) / name
                shutil.copy2(source, target.parent / source.name)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    target = root / "bin" / "ffmpeg.exe"
    if target.is_file() and target.stat().st_size > MIN_SIZE:
        log(f"already present: {target}")
        return 0

    with tempfile.TemporaryDirectory(prefix="diora-ffmpeg-download-") as tmp:
        archive = Path(tmp) / "ffmpeg.zip"
        try:
            download(URL, archive)
            if archive.stat().st_size < MIN_SIZE:
                raise RuntimeError("Downloaded file is too small; aborting")
            extract(archive, target)
            if not target.is_file():
                raise RuntimeError("ffmpeg.exe was not copied to bin/")
        except Exception as exc:  # noqa: BLE001
            print(f"[ffmpeg] ERROR: {exc}", file=sys.stderr)
            return 1

    version = subprocess.run(
        [str(target), "-version"], capture_output=True, text=True, timeout=20
    )
    first_line = (version.stdout or "").splitlines()[0] if version.stdout else "unknown"
    log(f"installed: {first_line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
