"""User playlists, stored in ``data/library/playlists.json``.

Playlists are local: their tracks are copied into the file, so they are still
readable when the account is disconnected. The whole list is rewritten after
every change; it stays small (tens of playlists, a few hundred tracks).
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import replace
from typing import Any

from diora.adapters.storage.json_store import JsonStore
from diora.domain.models import LocalPlaylist, Track

logger = logging.getLogger(__name__)

MAX_NAME_LENGTH = 80


class PlaylistStore:
    def __init__(self, store: JsonStore) -> None:
        self._store = store
        self._items: list[LocalPlaylist] = self._load()

    # ------------------------------------------------------------------ load
    def _load(self) -> list[LocalPlaylist]:
        raw = self._store.read(default={}) or {}
        if not isinstance(raw, dict) or not isinstance(raw.get("playlists"), list):
            return []
        playlists: list[LocalPlaylist] = []
        for entry in raw["playlists"]:
            if not isinstance(entry, dict):
                continue
            try:
                playlist = LocalPlaylist.from_dict(entry)
            except (TypeError, ValueError):
                logger.warning("Skipping a corrupted playlist entry", exc_info=True)
                continue
            if playlist.id:
                playlists.append(playlist)
        return playlists

    # ------------------------------------------------------------------- read
    def all(self) -> list[LocalPlaylist]:
        return list(self._items)

    def get(self, playlist_id: str) -> LocalPlaylist | None:
        return next((item for item in self._items if item.id == playlist_id), None)

    # ---------------------------------------------------------------- changes
    def create(self, name: str) -> LocalPlaylist:
        playlist = LocalPlaylist(
            id=uuid.uuid4().hex[:12],
            name=clean_name(name) or "Sans titre",
            tracks=(),
            created_at=time.time(),
        )
        self._items.append(playlist)
        self._flush()
        return playlist

    def rename(self, playlist_id: str, name: str) -> bool:
        index = self._index(playlist_id)
        cleaned = clean_name(name)
        if index is None or not cleaned:
            return False
        self._items[index] = _replace(self._items[index], name=cleaned)
        self._flush()
        return True

    def delete(self, playlist_id: str) -> bool:
        index = self._index(playlist_id)
        if index is None:
            return False
        del self._items[index]
        self._flush()
        return True

    def move_playlist(self, playlist_id: str, delta: int) -> int | None:
        """Move one playlist by ``delta`` rows and return its new index."""
        index = self._index(playlist_id)
        if index is None:
            return None
        target = index + delta
        if not (0 <= target < len(self._items)):
            return None
        self._items[index], self._items[target] = self._items[target], self._items[index]
        self._flush()
        return target

    def add_track(self, playlist_id: str, track: Track) -> bool:
        index = self._index(playlist_id)
        if index is None or not track.id:
            return False
        playlist = self._items[index]
        if any(item.id == track.id for item in playlist.tracks):
            return False
        self._items[index] = _replace(playlist, tracks=(*playlist.tracks, track))
        self._flush()
        return True

    def remove_track(self, playlist_id: str, track_id: str) -> bool:
        index = self._index(playlist_id)
        if index is None:
            return False
        playlist = self._items[index]
        remaining = tuple(item for item in playlist.tracks if item.id != track_id)
        if len(remaining) == len(playlist.tracks):
            return False
        self._items[index] = _replace(playlist, tracks=remaining)
        self._flush()
        return True

    def move_track(self, playlist_id: str, index: int, delta: int) -> int | None:
        """Move one track by ``delta`` rows and return its new index."""
        playlist_index = self._index(playlist_id)
        if playlist_index is None:
            return None
        playlist = self._items[playlist_index]
        target = index + delta
        if not (0 <= index < len(playlist.tracks) and 0 <= target < len(playlist.tracks)):
            return None
        tracks = list(playlist.tracks)
        tracks[index], tracks[target] = tracks[target], tracks[index]
        self._items[playlist_index] = _replace(playlist, tracks=tuple(tracks))
        self._flush()
        return target

    # -------------------------------------------------------------- internals
    def _index(self, playlist_id: str) -> int | None:
        for index, item in enumerate(self._items):
            if item.id == playlist_id:
                return index
        return None

    def _flush(self) -> None:
        payload: dict[str, Any] = {
            "version": 1,
            "playlists": [item.to_dict() for item in self._items],
        }
        try:
            self._store.write(payload)
        except OSError:
            logger.warning("Could not save the playlists", exc_info=True)


def clean_name(name: str) -> str:
    return str(name).strip()[:MAX_NAME_LENGTH]


def _replace(playlist: LocalPlaylist, **changes: Any) -> LocalPlaylist:
    return replace(playlist, **changes)
