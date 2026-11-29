"""Listening history, persisted in ``data/library/history.json``."""

from __future__ import annotations

import logging

from diora.adapters.storage.history_store import HistoryStore
from diora.core.events import EventBus
from diora.domain.models import Track

logger = logging.getLogger(__name__)


class HistoryService:
    def __init__(self, store: HistoryStore, bus: EventBus) -> None:
        self._store = store
        self._bus = bus

    def add(self, track: Track) -> None:
        try:
            self._store.add(track)
        except OSError:
            logger.warning("Could not append to history", exc_info=True)
            return
        self._bus.publish("history.changed")

    def recent(self, limit: int = 40) -> list[tuple[float, Track]]:
        return self._store.recent(limit)

    def clear(self) -> None:
        self._store.clear()
        self._bus.publish("history.changed")
