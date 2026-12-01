"""Optional track thumbnails: disk cache, one download per video, UI events.

The feature is off by default. When it is on, each list requests the covers of
the tracks it is about to display; the service de-duplicates requests, loads
from ``data/cache/thumbnails`` when possible, and only then touches the network
in the background. ``thumbnail.ready`` is published on the bus, so the UI
receives the path on the Tk thread through ``UiBridge`` and no widget is ever
touched from a worker.

The cache lives for the session and across runs: a cover is downloaded once,
then reused by search results, history and the account feed.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
from pathlib import Path

from diora.adapters.youtube.thumbnails import ThumbnailDownloader
from diora.core.events import EventBus
from diora.core.tasks import TaskRunner
from diora.domain.models import Track

logger = logging.getLogger(__name__)


class ThumbnailService:
    def __init__(
        self,
        cache_dir: Path,
        bus: EventBus,
        runner: TaskRunner,
        enabled: bool = False,
        downloader: ThumbnailDownloader | None = None,
    ) -> None:
        self._dir = cache_dir / "thumbnails"
        self._dir.mkdir(parents=True, exist_ok=True)
        self._bus = bus
        self._runner = runner
        self._downloader = downloader or ThumbnailDownloader()
        self.enabled = enabled
        self._lock = threading.Lock()
        self._in_flight: set[str] = set()
        self._failed: set[str] = set()

    # ---------------------------------------------------------------- commands
    def request(self, track: Track) -> None:
        """Ask for ``track``'s cover; harmless to call repeatedly."""
        if not self.enabled or not track.id:
            return
        path = self.path_for(track)
        if path.is_file():
            # Republish cached covers: a list rebuilt after a theme change needs
            # the event again even though nothing was downloaded.
            self._publish(track.id, path)
            return
        with self._lock:
            if track.id in self._in_flight or track.id in self._failed:
                return
            self._in_flight.add(track.id)
        self._runner.submit(self._fetch, track, name=f"thumbnail:{track.id}")

    def path_for(self, track: Track) -> Path:
        return self._dir / f"{_cache_name(track.id)}.jpg"

    def clear(self) -> None:
        with self._lock:
            self._failed.clear()
        for path in self._dir.glob("*.jpg"):
            try:
                path.unlink()
            except OSError:
                pass

    def shutdown(self) -> None:
        self._runner.shutdown(wait=False)

    # ----------------------------------------------------------------- worker
    def _fetch(self, track: Track) -> None:
        try:
            data = self._downloader.download(track)
            path = self.path_for(track)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
        except Exception as exc:  # noqa: BLE001 - missing art is never fatal
            logger.debug("Thumbnail failed for %s: %s", track.id, exc)
            with self._lock:
                self._failed.add(track.id)
        else:
            self._publish(track.id, path)
        finally:
            with self._lock:
                self._in_flight.discard(track.id)

    def _publish(self, track_id: str, path: Path) -> None:
        self._bus.publish("thumbnail.ready", track_id=track_id, path=str(path))


def _cache_name(track_id: str) -> str:
    """A file name that is safe on Windows and stable across sessions."""
    safe = re.sub(r"[^A-Za-z0-9_-]", "", track_id)
    if safe and len(safe) <= 64:
        return safe
    return hashlib.sha1(track_id.encode("utf-8")).hexdigest()[:20]
