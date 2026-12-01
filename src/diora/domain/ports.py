"""Ports (interfaces) between the domain and the outside world.

Services only depend on these Protocols. Swapping YouTube for another source,
mpv for another player, or JSON files for a database means writing a new
adapter and changing one line in ``app.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Protocol, runtime_checkable

from diora.domain.models import AccountInfo, MediaMode, Playlist, ResolvedStream, Track


@runtime_checkable
class SearchProvider(Protocol):
    def search(self, query: str, limit: int) -> list[Track]:
        """Return at most ``limit`` tracks matching ``query``."""


@runtime_checkable
class RadioProvider(Protocol):
    """Public radio catalogue with optional country/language/tag filters."""

    def search(
        self,
        query: str,
        limit: int,
        *,
        country: str = "",
        language: str = "",
        tag: str = "",
    ) -> list[Track]:
        """Return stations matching the text and the optional filters."""

    def countries(self, limit: int) -> list[str]:
        """Most populated countries in the catalogue."""

    def languages(self, limit: int) -> list[str]:
        """Most used languages in the catalogue."""

    def tags(self, limit: int) -> list[str]:
        """Most used categories/tags in the catalogue."""


@runtime_checkable
class FeedProvider(Protocol):
    """Signed-in YouTube surfaces: home recommendations and saved playlists."""

    def home(self, limit: int) -> list[Track]:
        """Return the personalised home feed for the connected account."""

    def playlists(self, limit: int) -> list[Playlist]:
        """Return the playlists saved to the connected account."""

    def playlist_items(self, playlist_id: str, limit: int) -> list[Track]:
        """Return the tracks of one playlist."""

    def related(self, video_id: str, limit: int) -> list[Track]:
        """Return the videos YouTube suggests after ``video_id``.

        Unlike the home feed, this surface exists without an account: the panel
        can be shown to signed-out users too.
        """


@runtime_checkable
class StreamResolver(Protocol):
    def resolve(self, track: Track, mode: MediaMode = MediaMode.AUDIO) -> ResolvedStream:
        """Return a playable stream URL for ``track`` or raise StreamResolveError."""


@runtime_checkable
class MediaDownloader(Protocol):
    def download(
        self,
        track: Track,
        mode: MediaMode,
        on_progress: Callable[[float], None] | None = None,
    ) -> Path:
        """Save ``track`` to disk in ``mode`` and return the resulting file."""


@runtime_checkable
class HotkeyListener(Protocol):
    """System-wide hotkey backend (``RegisterHotKey`` on Windows)."""

    @property
    def error(self) -> str | None:
        """Why the last registration failed, or ``None``."""

    def start(self, combo: str, on_press: Callable[[], None]) -> None:
        """Register ``combo``; ``on_press`` runs on the listener thread."""

    def stop(self) -> None:
        """Unregister the combo and stop the listener thread."""


@runtime_checkable
class AudioEngine(Protocol):
    """Minimal playback backend contract. Events are pushed through callbacks."""

    def start(self) -> None: ...

    def load(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        start: float = 0.0,
        audio_url: str | None = None,
    ) -> None: ...


    def play(self) -> None: ...

    def pause(self) -> None: ...

    def stop(self) -> None: ...

    def seek(self, position: float) -> None: ...

    def set_volume(self, volume: int) -> None: ...

    def set_mute(self, muted: bool) -> None: ...

    def start_recording(self, path: str) -> None: ...

    def stop_recording(self) -> None: ...

    def close(self) -> None: ...


@runtime_checkable
class AccountRepository(Protocol):
    def load(self) -> AccountInfo: ...

    def save(self, info: AccountInfo) -> None: ...

    def clear(self) -> None: ...
