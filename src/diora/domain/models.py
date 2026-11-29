"""Pure domain objects: no Tk, no network, no file system."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any


@dataclass(frozen=True, slots=True)
class Track:
    """Anything playable. ``source`` lets radio or local files join later."""

    id: str
    title: str
    channel: str = ""
    duration: float | None = None
    source: str = "youtube"
    thumbnail: str | None = None

    @property
    def watch_url(self) -> str:
        if self.source == "youtube":
            return f"https://www.youtube.com/watch?v={self.id}"
        return self.id

    @classmethod
    def from_youtube_entry(cls, entry: dict[str, Any]) -> Track:
        duration = entry.get("duration")
        return cls(
            id=str(entry.get("id") or ""),
            title=(entry.get("title") or "Sans titre").strip(),
            channel=(entry.get("channel") or entry.get("uploader") or "").strip(),
            duration=float(duration) if isinstance(duration, (int, float)) else None,
            source="youtube",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "channel": self.channel,
            "duration": self.duration,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Track:
        return cls(
            id=str(data.get("id", "")),
            title=str(data.get("title", "")),
            channel=str(data.get("channel", "")),
            duration=data.get("duration"),
            source=str(data.get("source", "youtube")),
        )


@dataclass(frozen=True, slots=True)
class ResolvedStream:
    """A short-lived direct media URL returned by a source adapter."""

    url: str
    headers: dict[str, str] = field(default_factory=dict)
    expires_at: float | None = None


class PlaybackStatus(StrEnum):
    IDLE = "idle"
    LOADING = "loading"
    PLAYING = "playing"
    PAUSED = "paused"
    ERROR = "error"


@dataclass(frozen=True)
class PlaybackState:
    status: PlaybackStatus = PlaybackStatus.IDLE
    track: Track | None = None
    position: float = 0.0
    duration: float = 0.0
    volume: int = 70
    muted: bool = False
    error: str | None = None

    @property
    def is_active(self) -> bool:
        return self.status in (PlaybackStatus.LOADING, PlaybackStatus.PLAYING, PlaybackStatus.PAUSED)

    def evolve(self, **changes: Any) -> PlaybackState:
        return replace(self, **changes)


@dataclass(frozen=True)
class AccountInfo:
    connected: bool = False
    display_name: str | None = None
    browser: str = ""
    imported_at: str | None = None
    cookie_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "display_name": self.display_name,
            "browser": self.browser,
            "imported_at": self.imported_at,
            "cookie_count": self.cookie_count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AccountInfo:
        return cls(
            connected=bool(data.get("connected", False)),
            display_name=data.get("display_name"),
            browser=str(data.get("browser", "")),
            imported_at=data.get("imported_at"),
            cookie_count=int(data.get("cookie_count", 0)),
        )
