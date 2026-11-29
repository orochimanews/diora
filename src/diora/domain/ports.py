"""Ports (interfaces) between the domain and the outside world.

Services only depend on these Protocols. Swapping YouTube for another source,
mpv for another player, or JSON files for a database means writing a new
adapter and changing one line in ``app.py``.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from diora.domain.models import AccountInfo, ResolvedStream, Track


@runtime_checkable
class SearchProvider(Protocol):
    def search(self, query: str, limit: int) -> list[Track]:
        """Return at most ``limit`` tracks matching ``query``."""


@runtime_checkable
class StreamResolver(Protocol):
    def resolve(self, track: Track) -> ResolvedStream:
        """Return a playable stream URL for ``track`` or raise StreamResolveError."""


@runtime_checkable
class AudioEngine(Protocol):
    """Minimal audio backend contract. Events are pushed through callbacks."""

    def start(self) -> None: ...

    def load(self, url: str, headers: dict[str, str] | None = None) -> None: ...

    def play(self) -> None: ...

    def pause(self) -> None: ...

    def stop(self) -> None: ...

    def seek(self, position: float) -> None: ...

    def set_volume(self, volume: int) -> None: ...

    def set_mute(self, muted: bool) -> None: ...

    def close(self) -> None: ...


@runtime_checkable
class AccountRepository(Protocol):
    def load(self) -> AccountInfo: ...

    def save(self, info: AccountInfo) -> None: ...

    def clear(self) -> None: ...
