"""Save a YouTube track to disk with yt-dlp.

Contrary to streaming, downloading asks yt-dlp for a full file, so it needs
ffmpeg: the audio is converted to MP3 and the video is merged into an MP4.
``scripts/fetch_ffmpeg.py`` puts a binary next to mpv; a system installation is
used when there is no bundled copy.

The adapter never lets a yt-dlp traceback reach the UI: every failure becomes a
``DownloadError`` carrying a French, actionable message.
"""

from __future__ import annotations

import logging
import re
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yt_dlp

from diora.adapters.youtube.ytdlp_client import _friendly_error, _YtDlpLogger
from diora.core.errors import DownloadError
from diora.domain.models import MediaMode, Track

logger = logging.getLogger(__name__)

AUDIO_FORMAT = "bestaudio[ext=m4a]/bestaudio/best"
VIDEO_FORMAT = "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"
AUDIO_SUFFIX = ".mp3"
VIDEO_SUFFIX = ".mp4"
MAX_STEM = 90

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class YtDlpDownloader:
    def __init__(
        self,
        downloads_dir: Path,
        ffmpeg_path: Path | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._downloads_dir = Path(downloads_dir)
        self._ffmpeg_path = ffmpeg_path
        self._timeout = timeout
        self._downloads_dir.mkdir(parents=True, exist_ok=True)

    def download(
        self,
        track: Track,
        mode: MediaMode,
        on_progress: Callable[[float], None] | None = None,
    ) -> Path:
        if not self._ffmpeg_available():
            raise DownloadError(
                "ffmpeg est introuvable : il est nécessaire pour enregistrer un fichier. "
                "Lancez scripts/fetch_ffmpeg.py puis réessayez."
            )

        base = self._downloads_dir / _safe_stem(track.title, track.id or "video")
        options = self._options(mode, base, on_progress)
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.extract_info(track.watch_url, download=True)
        except Exception as exc:  # noqa: BLE001 - yt-dlp raises its own hierarchy
            logger.warning("Download failed for %s: %s", track.id, exc)
            raise DownloadError(_friendly_download_error(exc)) from exc

        path = _find_result(base, AUDIO_SUFFIX if mode is MediaMode.AUDIO else VIDEO_SUFFIX)
        if path is None:
            raise DownloadError("Le fichier téléchargé est introuvable dans le dossier local.")
        return path

    # ---------------------------------------------------------------- helpers
    def _options(
        self,
        mode: MediaMode,
        base: Path,
        on_progress: Callable[[float], None] | None,
    ) -> dict[str, Any]:
        audio = mode is MediaMode.AUDIO
        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "noplaylist": True,
            "overwrites": True,
            "continuedl": True,
            "socket_timeout": self._timeout,
            "retries": 2,
            "windowsfilenames": True,
            "logger": _YtDlpLogger(),
            # '%' starts a yt-dlp template field; the user's title must stay literal.
            "outtmpl": str(base).replace("%", "%%") + ".%(ext)s",
            "format": AUDIO_FORMAT if audio else VIDEO_FORMAT,
            "progress_hooks": [_progress_hook(on_progress)],
        }
        if audio:
            options["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ]
        else:
            options["merge_output_format"] = "mp4"
        if self._ffmpeg_path is not None and self._ffmpeg_path.is_file():
            options["ffmpeg_location"] = str(self._ffmpeg_path)
        return options

    def _ffmpeg_available(self) -> bool:
        return bool(
            (self._ffmpeg_path is not None and self._ffmpeg_path.is_file())
            or shutil.which("ffmpeg")
        )


def _safe_stem(title: str, video_id: str) -> str:
    cleaned = _INVALID_CHARS.sub("_", title or "").strip(" .")
    cleaned = " ".join(cleaned.split())[:MAX_STEM].rstrip(" .")
    return f"{cleaned or 'Sans titre'} [{video_id}]"


def _progress_hook(
    on_progress: Callable[[float], None] | None,
) -> Callable[[dict[str, Any]], None]:
    last = {"at": 0.0, "value": -1.0}

    def hook(entry: dict[str, Any]) -> None:
        if on_progress is None:
            return
        status = entry.get("status")
        if status == "finished":
            _emit(on_progress, 1.0)
            return
        if status != "downloading":
            return
        total = entry.get("total_bytes") or entry.get("total_bytes_estimate") or 0
        done = entry.get("downloaded_bytes") or 0
        if not total:
            return
        value = min(0.99, float(done) / float(total))
        now = time.monotonic()
        # yt-dlp calls this many times per second; the UI only needs a tick.
        if value - last["value"] < 0.01 and now - last["at"] < 0.5:
            return
        last["at"] = now
        last["value"] = value
        _emit(on_progress, value)

    return hook


def _emit(callback: Callable[[float], None], value: float) -> None:
    try:
        callback(max(0.0, min(1.0, value)))
    except Exception:  # noqa: BLE001 - a UI listener must not break the download
        logger.debug("Download progress listener failed", exc_info=True)


def _find_result(base: Path, expected_suffix: str) -> Path | None:
    # ``Path.glob`` reads ``[`` as a character class, and YouTube ids/titles
    # commonly contain brackets: compare the names literally instead.
    prefix = base.name + "."
    candidates = [
        path
        for path in base.parent.iterdir()
        if path.is_file()
        and path.name.startswith(prefix)
        and path.suffix.lower() not in {".part", ".ytdl", ".temp"}
    ]
    if not candidates:
        return None
    for path in candidates:
        if path.suffix.lower() == expected_suffix:
            return path
    return max(candidates, key=lambda path: path.stat().st_mtime)


def _friendly_download_error(exc: Exception) -> str:
    text = str(exc).lower()
    if "ffmpeg" in text and ("not found" in text or "not installed" in text or "could not" in text):
        return (
            "ffmpeg est introuvable ou illisible. "
            "Lancez scripts/fetch_ffmpeg.py puis réessayez."
        )
    if "no space left" in text or "disk full" in text:
        return "Le disque est plein : libérez de l'espace puis réessayez."
    if "permission" in text or "access is denied" in text:
        return "Impossible d'écrire dans le dossier local (droits insuffisants)."
    return _friendly_error(exc)
