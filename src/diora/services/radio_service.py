"""Radio use case: search, favourites and local stream recording.

The catalogue itself is an adapter (``adapters/radio``); this service adds the
things that belong to the application: a small TTL cache, background execution,
bus events, the favourite list on disk and the recording file naming.

Recording is delegated to ``PlaybackService``: mpv records the stream it is
already playing (``stream-record``), so there is no second HTTP connection and
no ffmpeg dependency. The resulting file lands in ``data/recordings``.
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
from pathlib import Path

from diora.adapters.storage.cache import TtlCache
from diora.adapters.storage.radio_favorites_store import RadioFavoritesStore
from diora.core.errors import DioraError
from diora.core.events import EventBus
from diora.core.tasks import TaskRunner
from diora.domain.models import LocalMedia, MediaMode, PlaybackStatus, Track
from diora.domain.ports import RadioProvider
from diora.services.download_service import DownloadService
from diora.services.playback_service import PlaybackService

logger = logging.getLogger(__name__)

RADIO_LIMIT = 40
RADIO_TTL = 6 * 60 * 60
FILTERS_TTL = 6 * 60 * 60
FILTERS_COUNT = 50
TOPIC_FAVORITES = "radio.favorites_changed"
TOPIC_FILTERS = "radio.filters_ready"

CODEC_EXTENSIONS = {
    "mp3": "mp3",
    "mp2": "mp2",
    "aac": "aac",
    "aac+": "aac",
    "ogg": "ogg",
    "opus": "opus",
    "flac": "flac",
    "wma": "wma",
}


class RadioService:
    def __init__(
        self,
        provider: RadioProvider,
        store: RadioFavoritesStore,
        cache: TtlCache,
        runner: TaskRunner,
        bus: EventBus,
        playback: PlaybackService,
        recordings_dir: Path,
        downloads: DownloadService | None = None,
        limit: int = RADIO_LIMIT,
    ) -> None:
        self._provider = provider
        self._store = store
        self._cache = cache
        self._runner = runner
        self._bus = bus
        self._playback = playback
        self._recordings_dir = recordings_dir
        self._downloads = downloads
        self.limit = limit
        self._token = 0
        self._filters_loading = False
        self._recording_track: Track | None = None
        self._recording_file: Path | None = None
        self._bus.subscribe("player.recording", self._on_recording_event)

    # ----------------------------------------------------------------- search
    def search(
        self,
        query: str,
        *,
        country: str = "",
        language: str = "",
        tag: str = "",
    ) -> None:
        query = " ".join(query.split())
        country = country.strip()
        language = language.strip()
        tag = tag.strip()

        self._token += 1
        token = self._token
        cache_key = (
            f"radio::{self.limit}::{query.casefold()}::{country.casefold()}"
            f"::{language.casefold()}::{tag.casefold()}"
        )
        cached = self._cache.get(cache_key, ttl=RADIO_TTL)
        if cached is not None:
            tracks = [Track.from_dict(item) for item in cached]
            self._bus.publish("radio.completed", query=query, tracks=tracks, cached=True)
            return

        self._bus.publish("radio.started", query=query)
        self._runner.submit(
            self._run_search,
            query,
            country,
            language,
            tag,
            cache_key,
            token,
            name=f"radio:{query or 'popular'}",
        )

    def _run_search(
        self,
        query: str,
        country: str,
        language: str,
        tag: str,
        cache_key: str,
        token: int,
    ) -> None:
        try:
            tracks = self._provider.search(
                query,
                self.limit,
                country=country,
                language=language,
                tag=tag,
            )
        except Exception as exc:  # noqa: BLE001 - adapters raise DioraError
            message = str(exc) or "La recherche de radios a échoué."
            logger.warning("Radio search failed: %s", message)
            if token == self._token:
                self._bus.publish("radio.failed", query=query, message=message)
                self._bus.publish("toast", message=message, kind="error")
            return

        self._cache.set(cache_key, [track.to_dict() for track in tracks])
        if token != self._token:
            return
        self._bus.publish("radio.completed", query=query, tracks=tracks, cached=False)

    # --------------------------------------------------------------- filters
    def load_filters(self, force: bool = False) -> None:
        """Load or republish the country/language/tag lists.

        The lists are republished on every call so a view rebuilt after a theme
        change fills its menus again; only a missing or expired cache costs a
        network request.
        """
        if not force:
            cached = self._cache.get("radio::filters", ttl=FILTERS_TTL)
            if isinstance(cached, dict):
                self._publish_filters(cached)
                return
        if self._filters_loading and not force:
            return
        self._filters_loading = True
        self._runner.submit(self._run_load_filters, name="radio:filters")

    def _run_load_filters(self) -> None:
        filters: dict[str, list[str]] = {"countries": [], "languages": [], "tags": []}
        failed = False
        for key, loader in (
            ("countries", self._provider.countries),
            ("languages", self._provider.languages),
            ("tags", self._provider.tags),
        ):
            try:
                filters[key] = loader(FILTERS_COUNT)
            except Exception as exc:  # noqa: BLE001 - one list may fail alone
                failed = True
                logger.warning("Radio filters %s failed: %s", key, exc)
        self._filters_loading = False
        if not failed:
            self._cache.set("radio::filters", filters)
        if any(filters.values()) or not failed:
            self._publish_filters(filters)

    def _publish_filters(self, filters: dict[str, list[str]]) -> None:
        self._bus.publish(
            TOPIC_FILTERS,
            countries=list(filters.get("countries", [])),
            languages=list(filters.get("languages", [])),
            tags=list(filters.get("tags", [])),
        )

    def clear_cache(self) -> None:
        self._cache.clear()

    # -------------------------------------------------------------- favourites
    def favorites(self) -> list[Track]:
        return self._store.all()

    def is_favorite(self, track_id: str) -> bool:
        return self._store.has(track_id)

    def add_favorite(self, track: Track) -> bool:
        if not self._store.add(track):
            return False
        self._bus.publish(TOPIC_FAVORITES)
        self._toast(f"« {_short(track.title)} » ajoutée aux favoris.", "success")
        return True

    def remove_favorite(self, track_id: str) -> bool:
        if not self._store.remove(track_id):
            return False
        self._bus.publish(TOPIC_FAVORITES)
        return True

    def toggle_favorite(self, track: Track) -> bool:
        """Add the station to the favourites, or remove it. Returns the new state."""
        if self.is_favorite(track.id):
            self.remove_favorite(track.id)
            return False
        return self.add_favorite(track)

    # --------------------------------------------------------------- recording
    @property
    def is_recording(self) -> bool:
        return self._playback.is_recording

    @property
    def recordings_dir(self) -> Path:
        return self._recordings_dir

    def toggle_recording(self) -> None:
        if self._playback.is_recording:
            path = self._playback.recording_path
            self._playback.stop_recording()
            name = Path(path).name if path else ""
            self._toast(
                f"Enregistrement arrêté : {name}" if name else "Enregistrement arrêté.",
                "success",
            )
            return

        state = self._playback.state
        track = state.track
        if (
            track is None
            or track.source != "radio"
            or state.status not in (PlaybackStatus.PLAYING, PlaybackStatus.PAUSED)
        ):
            self._toast("Lancez une radio avant d'enregistrer.", "info")
            return

        path = self.recording_path_for(track)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._playback.start_recording(path)
        except (DioraError, OSError) as exc:
            self._toast(str(exc) or "Impossible de démarrer l'enregistrement.", "error")
            return
        self._recording_track = track
        self._recording_file = path
        self._toast(f"Enregistrement en cours : {path.name}", "success")

    def recording_path_for(self, track: Track, now: float | None = None) -> Path:
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(now or time.time()))
        return self._recordings_dir / f"{_slug(track.title)}-{stamp}.{_extension(track)}"

    # -------------------------------------------------------------- internals
    def _on_recording_event(self, recording: bool, path: str | None = None) -> None:
        """Index the file once mpv has finished writing it.

        ``stop_recording`` only sends the property change: mpv flushes the file
        asynchronously, so the size is read in a worker after a short wait. This
        is what makes the recording appear in the Local tab.
        """
        if recording:
            return
        track = self._recording_track
        pending = self._recording_file
        self._recording_track = None
        self._recording_file = None
        if track is None or pending is None or self._downloads is None:
            return
        if path and str(pending) != path:
            return
        # Often mpv has already flushed the file when the event arrives: index
        # it now so a quick close does not lose the Local entry. Otherwise wait
        # for the writer in a worker.
        try:
            if pending.stat().st_size > 0:
                self._index_recording(track, pending, wait=False)
                return
        except OSError:
            pass
        self._runner.submit(
            self._index_recording,
            track,
            pending,
            name="radio:index-recording",
        )

    def _index_recording(self, track: Track, path: Path, wait: bool = True) -> None:
        if self._downloads is None:
            return
        size = _size(path)
        if size <= 0 and wait:
            for _attempt in range(20):
                time.sleep(0.1)
                size = _size(path)
                if size > 0:
                    break
        if size <= 0:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            self._toast("Aucune donnée n'a été enregistrée (flux interrompu ?).", "info")
            return
        self._downloads.register(
            LocalMedia(
                path=str(path),
                title=track.title,
                channel=track.channel,
                duration=None,
                thumbnail=track.thumbnail,
                mode=MediaMode.AUDIO,
                size_bytes=size,
                created_at=time.time(),
                video_id=track.id,
            )
        )

    def _toast(self, message: str, kind: str) -> None:
        self._bus.publish("toast", message=message, kind=kind)


def _extension(track: Track) -> str:
    codec = (track.codec or "").strip().lower()
    if codec == "hls" or ".m3u8" in track.id.lower():
        return "ts"
    return CODEC_EXTENSIONS.get(codec, "mp3")


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _slug(title: str, limit: int = 60) -> str:
    text = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")
    return text[:limit].strip("-") or "radio"


def _short(title: str, limit: int = 48) -> str:
    title = (title or "Sans titre").strip()
    return title if len(title) <= limit else title[: limit - 1] + "…"
