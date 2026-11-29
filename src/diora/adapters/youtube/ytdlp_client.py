"""YouTube adapter built on yt-dlp.

yt-dlp does two jobs for us:

1. **search** - ``ytsearchN:query`` needs no API key and no quota;
2. **stream resolution** - it returns a direct audio URL that mpv can play.
   That URL is not the web player: there is no ad, no tracking script, and it
   works with the window minimized.

Deliberate choice: account cookies are *not* sent when resolving the stream.
Since 2026 YouTube answers authenticated sessions with SABR-only formats that
need a PO token, and yt-dlp fails with "Requested format is not available"
while the anonymous request still works. Cookies are for identity, not for
playback. ``send_cookies_to_player`` can flip this if YouTube changes again.

An adapter error always becomes a French, actionable ``DioraError``: raw yt-dlp
tracebacks never reach the UI.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import yt_dlp

from diora.core.errors import MediaSourceError, StreamResolveError
from diora.domain.models import ResolvedStream, Track

logger = logging.getLogger(__name__)

STREAM_TTL = 5 * 60 * 60  # googlevideo URLs live about six hours

QUALITY_FORMATS = {
    "best": "bestaudio/best",
    "medium": "bestaudio[abr<=128]/bestaudio/best",
    "low": "bestaudio[abr<=96]/bestaudio/best",
}


class _YtDlpLogger:
    """Route yt-dlp output to our logger instead of stderr."""

    def debug(self, message: str) -> None:
        if message.startswith("[debug] "):
            logger.debug("%s", message[8:])

    def info(self, message: str) -> None:
        logger.debug("%s", message)

    def warning(self, message: str) -> None:
        logger.debug("yt-dlp: %s", message)

    def error(self, message: str) -> None:
        logger.warning("yt-dlp: %s", message)


def _friendly_error(exc: Exception) -> str:
    text = str(exc)
    lowered = text.lower()
    if "sign in to confirm" in lowered or "not a bot" in lowered:
        return (
            "YouTube demande une vérification (anti-robot). "
            "Réessayez plus tard ou importez vos cookies de compte."
        )
    if "private video" in lowered or "video unavailable" in lowered:
        return "Cette vidéo est privée ou indisponible."
    if "age" in lowered and "restrict" in lowered:
        return "Cette vidéo est réservée aux adultes. Importez vos cookies de compte."
    if "requested format is not available" in lowered or "po token" in lowered:
        return (
            "YouTube a changé son format de diffusion. "
            "Mettez yt-dlp à jour (Paramètres > À propos)."
        )
    if "http error 403" in lowered:
        return "YouTube a refusé le flux (403). Mettez yt-dlp à jour et réessayez."
    if "getaddrinfo" in lowered or "timed out" in lowered or "connection" in lowered:
        return "Connexion à YouTube impossible. Vérifiez votre réseau."
    if "unsupported url" in lowered:
        return "Ce lien n'est pas une vidéo YouTube valide."
    clean = text.replace("ERROR: ", "").strip().splitlines()[0] if text.strip() else "erreur inconnue"
    return f"YouTube a renvoyé une erreur : {clean[:180]}"


class YtDlpSource:
    def __init__(
        self,
        cache_dir: Path,
        quality: str = "best",
        cookies_file: Path | None = None,
        send_cookies: bool = False,
        timeout: float = 20.0,
    ) -> None:
        self._cache_dir = cache_dir
        self._quality = quality if quality in QUALITY_FORMATS else "best"
        self._cookies_file = cookies_file
        self._send_cookies = send_cookies
        self._timeout = timeout
        self._cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def name(self) -> str:
        return f"yt-dlp {yt_dlp.version.__version__}"

    # ---------------------------------------------------------------- search
    def search(self, query: str, limit: int) -> list[Track]:
        query = query.strip()
        if not query:
            return []
        limit = max(1, min(50, int(limit)))
        options = self._base_options()
        options["extract_flat"] = "in_playlist"
        options["noplaylist"] = True
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
        except Exception as exc:  # noqa: BLE001 - yt-dlp raises its own hierarchy
            logger.warning("Search failed for %r: %s", query, exc)
            raise MediaSourceError(_friendly_error(exc)) from exc

        entries = (info or {}).get("entries") or []
        tracks: list[Track] = []
        for entry in entries:
            if not isinstance(entry, dict) or not entry.get("id"):
                continue
            track = Track.from_youtube_entry(entry)
            if track.source == "youtube" and track.id:
                tracks.append(track)
        return tracks

    # --------------------------------------------------------------- resolve
    def resolve(self, track: Track) -> ResolvedStream:
        options = self._base_options()
        options["format"] = QUALITY_FORMATS[self._quality]
        options["noplaylist"] = True
        if self._send_cookies and self._cookies_file and self._cookies_file.is_file():
            options["cookiefile"] = str(self._cookies_file)
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(track.watch_url, download=False)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Resolve failed for %s: %s", track.id, exc)
            raise StreamResolveError(_friendly_error(exc)) from exc

        if not isinstance(info, dict):
            raise StreamResolveError("YouTube n'a renvoyé aucune information pour cette vidéo.")
        url = info.get("url")
        if not url:
            url = self._first_format_url(info)
        if not url:
            raise StreamResolveError(
                "Aucun flux audio disponible pour cette vidéo. "
                "Mettez yt-dlp à jour si le problème persiste."
            )
        headers = info.get("http_headers") or {}
        return ResolvedStream(
            url=str(url),
            headers={str(k): str(v) for k, v in headers.items() if k and v},
            expires_at=time.time() + STREAM_TTL,
        )

    # ---------------------------------------------------------------- helpers
    def _base_options(self) -> dict[str, Any]:
        return {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noprogress": True,
            "cachedir": str(self._cache_dir),
            "socket_timeout": self._timeout,
            "retries": 2,
            "logger": _YtDlpLogger(),
            "nocheckcertificate": False,
            "extractor_args": {"youtube": {"player_client": ["default"]}},
        }

    @staticmethod
    def _first_format_url(info: dict[str, Any]) -> str | None:
        formats = info.get("formats") or []
        audio = [fmt for fmt in formats if fmt.get("acodec") not in (None, "none")]
        for fmt in reversed(audio):
            if fmt.get("url"):
                return fmt["url"]
        return None


def installed_version() -> str:
    return yt_dlp.version.__version__
