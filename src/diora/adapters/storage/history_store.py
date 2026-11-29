"""Recently played tracks, capped and de-duplicated."""

from __future__ import annotations

import logging
import time
from typing import Any

from diora.adapters.storage.json_store import JsonStore
from diora.domain.models import Track

logger = logging.getLogger(__name__)

MAX_ENTRIES = 100


class HistoryStore:
    def __init__(self, store: JsonStore) -> None:
        self._store = store
        self._items: list[dict[str, Any]] = []
        raw = store.read(default={}) or {}
        if isinstance(raw, dict) and isinstance(raw.get("items"), list):
            self._items = [item for item in raw["items"] if isinstance(item, dict)]

    def add(self, track: Track, played_at: float | None = None) -> None:
        entry = {"played_at": played_at or time.time(), "track": track.to_dict()}
        self._items = [item for item in self._items if item.get("track", {}).get("id") != track.id]
        self._items.insert(0, entry)
        del self._items[MAX_ENTRIES:]
        self._flush()

    def recent(self, limit: int = 30) -> list[tuple[float, Track]]:
        result: list[tuple[float, Track]] = []
        for item in self._items[:limit]:
            try:
                result.append((float(item["played_at"]), Track.from_dict(item["track"])))
            except (KeyError, TypeError, ValueError):
                continue
        return result

    def clear(self) -> None:
        self._items = []
        self._flush()

    def _flush(self) -> None:
        try:
            self._store.write({"version": 1, "items": self._items})
        except OSError:
            logger.warning("Could not save the history", exc_info=True)
