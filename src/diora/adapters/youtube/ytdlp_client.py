"""YouTube adapter built on yt-dlp.

yt-dlp does two jobs for us:

1. **search** - ``ytsearchN:query`` needs no API key and no quota;
2. **stream resolution** - it returns a direct audio URL that mpv can play.
   That URL is not the web player: there is no ad, no tracking script, and it
   works with the window minimized. Video mode asks for a progressive (muxed)
   stream so mpv has one URL to play and seek in, letterboxed in our own panel.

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
from diora.domain.models import MediaMode, ResolvedStream, Track

logger = logging.getLogger(__name__)

STREAM_TTL = 5 * 60 * 60  # googlevideo URLs live about six hours
VIDEO_SUFFIXES = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v"}

QUALITY_FORMATS = {
    "best": "bestaudio/best",
    "medium": "bestaudio[abr<=128]/bestaudio/best",
    "low": "bestaudio[abr<=96]/bestaudio/best",
}

# Video mode wants the picture at up to 720p. YouTube no longer serves muxed
# progressive files, so this asks for a DASH pair (video-only + audio-only) and
# mpv plays the second stream as the soundtrack of the first. The older muxed
# "best" format is still accepted when a video happens to have one; the audio
# fallback keeps sound working if YouTube refuses everything else.
def _dash_pair(max_height: int) -> str:
    return f"bestvideo[height<={max_height}]+bestaudio/best/bestaudio"


VIDEO_FORMATS = {
    "best": _dash_pair(720),
    "medium": _dash_pair(480),
    "low": _dash_pair(360),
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


def _is_video_entry(entry: dict[str, Any]) -> bool:
    """Tell real videos apart from the channel/playlist cards in search results.

    ``ytsearch`` mixes both kinds: a channel entry has a 24-char id starting
    with ``UC`` and an ``ie_key`` of ``YoutubeTab``. Keeping it in the queue
    would make play/next fail on a URL that is not a watch page.
    """
    if entry.get("ie_key") not in (None, "Youtube"):
        return False
    return len(str(entry.get("id") or "")) == 11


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
            if not isinstance(entry, dict) or not _is_video_entry(entry):
                continue
            track = Track.from_youtube_entry(entry)
            if track.source == "youtube" and track.id:
                tracks.append(track)
        return tracks

    # --------------------------------------------------------------- resolve
    def resolve(self, track: Track, mode: MediaMode = MediaMode.AUDIO) -> ResolvedStream:
        if track.source == "local":
            return self._resolve_local(track, mode)
        video = mode is MediaMode.VIDEO
        options = self._base_options()
        options["format"] = (VIDEO_FORMATS if video else QUALITY_FORMATS)[self._quality]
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
        audio_url: str | None = None
        parts = info.get("requested_formats") or []
        if video and len(parts) >= 2:
            picture = _pick_part(parts, video=True)
            sound = _pick_part(parts, video=False)
            if picture and sound:
                # DASH pair: mpv shows one URL and takes the other as its audio
                # track, which is how a picture and a sound stay in sync.
                url, audio_url = picture, sound
                headers = info.get("http_headers") or {}
                return ResolvedStream(
                    url=str(url),
                    headers={str(k): str(v) for k, v in headers.items() if k and v},
                    expires_at=time.time() + STREAM_TTL,
                    mode=MediaMode.VIDEO,
                    audio_url=str(audio_url),
                )

        url = info.get("url")
        if not url:
            url = self._first_format_url(info, video=video)
        if not url:
            raise StreamResolveError(
                "Aucun flux audio disponible pour cette vidéo. "
                "Mettez yt-dlp à jour si le problème persiste."
            )
        headers = info.get("http_headers") or {}
        # The selector fell back to a sound-only format: report audio so the UI
        # does not keep an empty video panel on screen.
        delivered = MediaMode.VIDEO if video and _has_picture(info) else MediaMode.AUDIO
        return ResolvedStream(
            url=str(url),
            headers={str(k): str(v) for k, v in headers.items() if k and v},
            expires_at=time.time() + STREAM_TTL,
            mode=delivered,
        )

    @staticmethod
    def _resolve_local(track: Track, mode: MediaMode) -> ResolvedStream:
        """A downloaded file is already a direct stream for mpv."""
        path = Path(track.id)
        if not path.is_file():
            raise StreamResolveError(
                "Ce fichier local est introuvable. Il a peut-être été déplacé ou supprimé."
            )
        has_picture = path.suffix.lower() in VIDEO_SUFFIXES
        delivered = MediaMode.VIDEO if mode is MediaMode.VIDEO and has_picture else MediaMode.AUDIO
        # Expired on purpose: the file may be deleted between two plays, and the
        # cheap existence check above must run every time.
        return ResolvedStream(
            url=str(path),
            expires_at=0.0,
            mode=delivered,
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
    def _first_format_url(info: dict[str, Any], video: bool = False) -> str | None:
        formats = info.get("formats") or []
        usable = [
            fmt
            for fmt in formats
            if fmt.get("acodec") not in (None, "none")
            and (not video or fmt.get("vcodec") not in (None, "none"))
        ]
        for fmt in reversed(usable):
            if fmt.get("url"):
                return fmt["url"]
        return None


def _has_picture(info: dict[str, Any]) -> bool:
    """True when the selected stream carries a video track."""
    return info.get("vcodec") not in (None, "none")


def _pick_part(parts: list[dict[str, Any]], *, video: bool) -> str | None:
    """URL of the audio-only or video-only half of a DASH pair."""
    for part in parts:
        codec = part.get("vcodec") if video else part.get("acodec")
        if codec not in (None, "none") and part.get("url"):
            return str(part["url"])
    return None


def installed_version() -> str:
    return yt_dlp.version.__version__
