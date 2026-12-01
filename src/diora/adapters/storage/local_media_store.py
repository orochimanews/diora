"""Index of the files downloaded by Diora, stored in ``data/library/downloads.json``.

The media files themselves live in ``data/downloads/``; this index only keeps
their metadata (title, channel, duration, size, format) so the Local tab can be
rendered without probing every file at startup.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from diora.adapters.storage.json_store import JsonStore
from diora.domain.models import LocalMedia, MediaMode

logger = logging.getLogger(__name__)


class LocalMediaStore:
    def __init__(self, store: JsonStore) -> None:
        self._store = store
        self._lock = threading.RLock()
        self._items: list[LocalMedia] = self._load()

    # ------------------------------------------------------------------ load
    def _load(self) -> list[LocalMedia]:
        raw = self._store.read(default={}) or {}
        if not isinstance(raw, dict) or not isinstance(raw.get("media"), list):
            return []
        items: list[LocalMedia] = []
        for entry in raw["media"]:
            if not isinstance(entry, dict):
                continue
            try:
                media = LocalMedia.from_dict(entry)
            except (TypeError, ValueError):
                logger.warning("Skipping a corrupted local media entry", exc_info=True)
                continue
            if media.path:
                items.append(media)
        return items

    # ------------------------------------------------------------------- read
    def all(self) -> list[LocalMedia]:
        with self._lock:
            return sorted(self._items, key=lambda item: item.created_at, reverse=True)

    def find(self, video_id: str, mode: MediaMode) -> LocalMedia | None:
        if not video_id:
            return None
        with self._lock:
            return next(
                (
                    item
                    for item in self._items
                    if item.video_id == video_id and item.mode is mode
                ),
                None,
            )

    # ---------------------------------------------------------------- changes
    def add(self, media: LocalMedia) -> None:
        if not media.path:
            return
        with self._lock:
            self._items = [item for item in self._items if item.path != media.path]
            self._items.append(media)
            self._flush()

    def remove(self, path: str) -> bool:
        with self._lock:
            remaining = [item for item in self._items if item.path != path]
            if len(remaining) == len(self._items):
                return False
            self._items = remaining
            self._flush()
            return True

    # -------------------------------------------------------------- internals
    def _flush(self) -> None:
        payload: dict[str, Any] = {
            "version": 1,
            "media": [item.to_dict() for item in self._items],
        }
        try:
            self._store.write(payload)
        except OSError:
            logger.warning("Could not save the local media index", exc_info=True)
