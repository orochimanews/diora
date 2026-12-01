"""Local playlists use case: create, rename, delete, edit their tracks.

Playlists are independent from the YouTube account: they live in
``data/library/playlists.json`` and every change is published on the bus so the
view and the player menu refresh without knowing the storage layer.
"""

from __future__ import annotations

import logging

from diora.adapters.storage.playlist_store import PlaylistStore, clean_name
from diora.core.events import EventBus
from diora.domain.models import LocalPlaylist, Track

logger = logging.getLogger(__name__)

TOPIC_CHANGED = "playlists.changed"


class PlaylistService:
    def __init__(self, store: PlaylistStore, bus: EventBus) -> None:
        self._store = store
        self._bus = bus

    # ------------------------------------------------------------------- read
    def all(self) -> list[LocalPlaylist]:
        return self._store.all()

    def get(self, playlist_id: str) -> LocalPlaylist | None:
        return self._store.get(playlist_id)

    def tracks(self, playlist_id: str) -> list[Track]:
        playlist = self._store.get(playlist_id)
        return list(playlist.tracks) if playlist is not None else []

    def first_playable(self) -> LocalPlaylist | None:
        """First playlist that actually has tracks, in display order."""
        for playlist in self._store.all():
            if playlist.tracks:
                return playlist
        return None

    # ---------------------------------------------------------------- create
    def create(self, name: str) -> LocalPlaylist | None:
        cleaned = clean_name(name)
        if not cleaned:
            return None
        playlist = self._store.create(cleaned)
        self._changed()
        self._toast(f"Playlist « {cleaned} » créée.", "success")
        return playlist

    def rename(self, playlist_id: str, name: str) -> bool:
        if not clean_name(name):
            return False
        if not self._store.rename(playlist_id, name):
            return False
        self._changed()
        return True

    def delete(self, playlist_id: str) -> bool:
        playlist = self._store.get(playlist_id)
        if playlist is None or not self._store.delete(playlist_id):
            return False
        self._changed()
        self._toast(f"Playlist « {playlist.name} » supprimée.", "success")
        return True

    def move_playlist(self, playlist_id: str, delta: int) -> int | None:
        target = self._store.move_playlist(playlist_id, delta)
        if target is not None:
            self._changed()
        return target

    # ----------------------------------------------------------------- tracks
    def add_track(self, playlist_id: str, track: Track) -> bool:
        playlist = self._store.get(playlist_id)
        if playlist is None:
            return False
        if any(item.id == track.id for item in playlist.tracks):
            self._toast(
                f"« {_short(track.title)} » est déjà dans « {playlist.name} ».", "info"
            )
            return False
        if not self._store.add_track(playlist_id, track):
            return False
        self._changed()
        self._toast(
            f"« {_short(track.title)} » ajouté à « {playlist.name} ».", "success"
        )
        return True

    def remove_track(self, playlist_id: str, track_id: str) -> bool:
        if not self._store.remove_track(playlist_id, track_id):
            return False
        self._changed()
        return True

    def move_track(self, playlist_id: str, index: int, delta: int) -> int | None:
        target = self._store.move_track(playlist_id, index, delta)
        if target is not None:
            self._changed()
        return target

    # -------------------------------------------------------------- internals
    def _changed(self) -> None:
        self._bus.publish(TOPIC_CHANGED)

    def _toast(self, message: str, kind: str) -> None:
        self._bus.publish("toast", message=message, kind=kind)


def _short(title: str, limit: int = 48) -> str:
    title = (title or "Sans titre").strip()
    return title if len(title) <= limit else title[: limit - 1] + "…"
