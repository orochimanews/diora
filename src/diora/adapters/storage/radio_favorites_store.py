"""Favourite radio stations, stored in ``data/library/radio_favorites.json``.

Stations are copied into the file with their metadata (name, country, tags,
stream URL). They stay usable without a network connection to the catalogue:
the stream URL is the identity of a favourite, exactly like ``Track.id``.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from diora.adapters.storage.json_store import JsonStore
from diora.domain.models import Track

logger = logging.getLogger(__name__)

MAX_FAVORITES = 300


class RadioFavoritesStore:
    def __init__(self, store: JsonStore) -> None:
        self._store = store
        self._lock = threading.RLock()
        self._items: list[Track] = self._load()

    # ------------------------------------------------------------------ load
    def _load(self) -> list[Track]:
        raw = self._store.read(default={}) or {}
        if not isinstance(raw, dict) or not isinstance(raw.get("stations"), list):
            return []
        stations: list[Track] = []
        for entry in raw["stations"]:
            if not isinstance(entry, dict):
                continue
            try:
                track = Track.from_dict(entry)
            except (TypeError, ValueError):
                logger.warning("Skipping a corrupted radio favourite", exc_info=True)
                continue
            if track.id:
                stations.append(track)
        return stations

    # ------------------------------------------------------------------- read
    def all(self) -> list[Track]:
        with self._lock:
            return list(self._items)

    def has(self, track_id: str) -> bool:
        with self._lock:
            return any(item.id == track_id for item in self._items)

    # ---------------------------------------------------------------- changes
    def add(self, track: Track) -> bool:
        if not track.id:
            return False
        with self._lock:
            if any(item.id == track.id for item in self._items):
                return False
            # Newest first: the station just marked is the one the user wants
            # to find again without scrolling.
            self._items.insert(0, track)
            del self._items[MAX_FAVORITES:]
            self._flush()
            return True

    def remove(self, track_id: str) -> bool:
        with self._lock:
            remaining = [item for item in self._items if item.id != track_id]
            if len(remaining) == len(self._items):
                return False
            self._items = remaining
            self._flush()
            return True

    # -------------------------------------------------------------- internals
    def _flush(self) -> None:
        payload: dict[str, Any] = {
            "version": 1,
            "stations": [item.to_dict() for item in self._items],
        }
        try:
            self._store.write(payload)
        except OSError:
            logger.warning("Could not save the radio favourites", exc_info=True)
