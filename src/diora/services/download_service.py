"""Local downloads use case: save YouTube tracks and list the saved files.

The work happens on its own thread pool so a large video never queues in front
of a stream resolution. Events are published on the bus (``downloads.*``) and
the Local view listens to them; nothing here touches a widget.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from diora.adapters.storage.local_media_store import LocalMediaStore
from diora.core.errors import DioraError
from diora.core.events import EventBus
from diora.core.tasks import TaskRunner
from diora.domain.models import LocalMedia, MediaMode, Track
from diora.domain.ports import MediaDownloader

logger = logging.getLogger(__name__)

TOPIC_CHANGED = "downloads.changed"
TOPIC_STARTED = "downloads.started"
TOPIC_PROGRESS = "downloads.progress"
TOPIC_COMPLETED = "downloads.completed"
TOPIC_FAILED = "downloads.failed"


class DownloadService:
    def __init__(
        self,
        downloader: MediaDownloader,
        store: LocalMediaStore,
        runner: TaskRunner,
        bus: EventBus,
    ) -> None:
        self._downloader = downloader
        self._store = store
        self._runner = runner
        self._bus = bus
        self._lock = threading.Lock()
        self._active: set[tuple[str, MediaMode]] = set()

    # ------------------------------------------------------------------- read
    def all(self) -> list[LocalMedia]:
        return [item for item in self._store.all() if Path(item.path).is_file()]

    def register(self, media: LocalMedia) -> None:
        """Index a file another service produced (a recorded radio stream).

        The Local tab renders the same ``LocalMediaStore``, so a recording shows
        up there without a second list to maintain. The file already exists;
        this only publishes the change.
        """
        if not media.path:
            return
        self._store.add(media)
        self._bus.publish(TOPIC_CHANGED)

    # --------------------------------------------------------------- download
    def download(self, track: Track, mode: MediaMode) -> bool:
        if track.source != "youtube" or not track.id:
            self._toast("Seules les pistes YouTube peuvent être enregistrées.", "info")
            return False

        existing = self._store.find(track.id, mode)
        if existing is not None:
            if Path(existing.path).is_file():
                self._toast(f"« {_short(track.title)} » est déjà enregistré.", "info")
                return False
            # The file was removed outside Diora: drop the stale entry.
            self._store.remove(existing.path)

        key = (track.id, mode)
        with self._lock:
            if key in self._active:
                self._toast(f"« {_short(track.title)} » est déjà en cours.", "info")
                return False
            self._active.add(key)

        logger.info("Download requested: %s (%s)", track.id, mode.value)
        self._bus.publish(
            TOPIC_STARTED,
            video_id=track.id,
            mode=mode.value,
            title=track.title,
        )
        self._toast(f"Téléchargement de « {_short(track.title)} » en cours…", "info")
        self._runner.submit(self._run, track, mode, name=f"download:{track.id}")
        return True

    def _run(self, track: Track, mode: MediaMode) -> None:
        key = (track.id, mode)
        try:
            path = self._downloader.download(
                track,
                mode,
                on_progress=lambda percent: self._progress(track.id, mode, percent),
            )
            stat = path.stat()
            media = LocalMedia(
                path=str(path),
                title=track.title,
                channel=track.channel,
                duration=track.duration,
                thumbnail=track.thumbnail,
                mode=mode,
                size_bytes=stat.st_size,
                created_at=time.time(),
                video_id=track.id,
            )
            self._store.add(media)
        except Exception as exc:  # noqa: BLE001 - adapter errors are already friendly
            message = str(exc) if isinstance(exc, DioraError) else f"Enregistrement impossible : {exc}"
            logger.error("Download failed for %s: %s", track.id, message)
            self._bus.publish(
                TOPIC_FAILED,
                video_id=track.id,
                mode=mode.value,
                message=message,
            )
            self._toast(message, "error")
            return
        finally:
            with self._lock:
                self._active.discard(key)

        logger.info("Download completed: %s -> %s", track.id, path)
        self._bus.publish(
            TOPIC_COMPLETED,
            video_id=track.id,
            mode=mode.value,
            title=track.title,
            path=str(path),
        )
        self._bus.publish(TOPIC_CHANGED)
        self._toast(
            f"« {_short(track.title)} » enregistré en {'audio' if mode is MediaMode.AUDIO else 'vidéo'}.",
            "success",
        )

    # ----------------------------------------------------------------- remove
    def remove(self, media: LocalMedia) -> bool:
        try:
            Path(media.path).unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not delete %s", media.path, exc_info=True)
            self._toast("Impossible de supprimer ce fichier : il est peut-être utilisé.", "error")
            return False
        self._store.remove(media.path)
        self._bus.publish(TOPIC_CHANGED)
        self._toast(f"« {_short(media.title)} » supprimé.", "success")
        return True

    # -------------------------------------------------------------- lifecycle
    def shutdown(self) -> None:
        self._runner.shutdown(wait=False)

    # -------------------------------------------------------------- internals
    def _progress(self, video_id: str, mode: MediaMode, percent: float) -> None:
        self._bus.publish(
            TOPIC_PROGRESS,
            video_id=video_id,
            mode=mode.value,
            percent=round(max(0.0, min(1.0, float(percent))), 3),
        )

    def _toast(self, message: str, kind: str) -> None:
        self._bus.publish("toast", message=message, kind=kind)


def _short(title: str, limit: int = 52) -> str:
    title = (title or "Sans titre").strip()
    return title if len(title) <= limit else title[: limit - 1] + "…"
