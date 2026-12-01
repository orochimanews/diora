"""Pure domain objects: no Tk, no network, no file system."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any

THUMBNAIL_WIDTH = 320


def pick_thumbnail(node: Any, preferred_width: int = THUMBNAIL_WIDTH) -> str | None:
    """Choose a small thumbnail URL from a YouTube ``thumbnails``/``sources`` node.

    Both API shapes are accepted: a bare URL string, or nested lists/dicts of
    ``{url, width, height}`` entries. The smallest image at least
    ``preferred_width`` wide is preferred (enough for a list row without
    downloading a 720p cover); otherwise the largest available is used.
    """
    if isinstance(node, str):
        return node.strip() or None
    candidates: list[tuple[int, str]] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            url = value.get("url")
            if isinstance(url, str) and url:
                width = value.get("width")
                candidates.append((int(width) if isinstance(width, (int, float)) else 0, url))
                return
            for key in ("thumbnails", "sources", "image", "thumbnailViewModel"):
                walk(value.get(key))
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(node)
    if not candidates:
        return None
    wide = [item for item in candidates if item[0] >= preferred_width]
    if wide:
        return min(wide, key=lambda item: item[0])[1]
    return max(candidates, key=lambda item: item[0])[1]


@dataclass(frozen=True, slots=True)
class Track:
    """Anything playable: a YouTube video, a local file or a radio station."""

    id: str
    title: str
    channel: str = ""
    duration: float | None = None
    source: str = "youtube"
    thumbnail: str | None = None
    # Stream hint reported by the source (radio: mp3, aac, hls...). Local files
    # and YouTube tracks leave it empty; it only picks the recording extension.
    codec: str = ""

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
            thumbnail=pick_thumbnail(entry.get("thumbnails") or entry.get("thumbnail")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "channel": self.channel,
            "duration": self.duration,
            "source": self.source,
            "thumbnail": self.thumbnail,
            "codec": self.codec,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Track:
        return cls(
            id=str(data.get("id", "")),
            title=str(data.get("title", "")),
            channel=str(data.get("channel", "")),
            duration=data.get("duration"),
            source=str(data.get("source", "youtube")),
            thumbnail=data.get("thumbnail"),
            codec=str(data.get("codec", "")),
        )


@dataclass(frozen=True, slots=True)
class Playlist:
    """A playlist owned by, or saved to, the connected account."""

    id: str
    title: str
    channel: str = ""
    count: int = 0
    thumbnail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "channel": self.channel,
            "count": self.count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Playlist:
        return cls(
            id=str(data.get("id", "")),
            title=str(data.get("title", "")),
            channel=str(data.get("channel", "")),
            count=int(data.get("count", 0) or 0),
        )


@dataclass(frozen=True, slots=True)
class LocalPlaylist:
    """A playlist kept inside Diora, independent from the YouTube account.

    The tracks are stored with the playlist itself (unlike an account playlist,
    which lives on YouTube): the list survives a logout and never needs the
    network to be displayed.
    """

    id: str
    name: str
    tracks: tuple[Track, ...] = ()
    created_at: float = 0.0

    @property
    def count(self) -> int:
        return len(self.tracks)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "created_at": self.created_at,
            "tracks": [track.to_dict() for track in self.tracks],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LocalPlaylist:
        raw_tracks = data.get("tracks")
        tracks: list[Track] = []
        if isinstance(raw_tracks, list):
            for item in raw_tracks:
                if not isinstance(item, dict):
                    continue
                track = Track.from_dict(item)
                if track.id:
                    tracks.append(track)
        name = str(data.get("name") or "").strip() or "Sans titre"
        try:
            created_at = float(data.get("created_at") or 0.0)
        except (TypeError, ValueError):
            created_at = 0.0
        return cls(
            id=str(data.get("id", "")),
            name=name,
            tracks=tuple(tracks),
            created_at=created_at,
        )


class MediaMode(StrEnum):
    """What the user asked to play: sound only, or sound plus picture."""

    AUDIO = "audio"
    VIDEO = "video"


@dataclass(frozen=True, slots=True)
class LocalMedia:
    """A file saved on disk by the download feature.

    The path is the identity of the media: a local file has no YouTube id once
    it is on disk, and the path is what mpv needs to play it. ``video_id`` is
    kept aside so a track can be recognised as already downloaded.
    """

    path: str
    title: str
    channel: str = ""
    duration: float | None = None
    thumbnail: str | None = None
    mode: MediaMode = MediaMode.AUDIO
    size_bytes: int = 0
    created_at: float = 0.0
    video_id: str = ""

    @property
    def id(self) -> str:
        return self.path

    def to_track(self) -> Track:
        return Track(
            id=self.path,
            title=self.title or "Sans titre",
            channel=self.channel,
            duration=self.duration,
            source="local",
            thumbnail=self.thumbnail,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "title": self.title,
            "channel": self.channel,
            "duration": self.duration,
            "thumbnail": self.thumbnail,
            "mode": self.mode.value,
            "size_bytes": self.size_bytes,
            "created_at": self.created_at,
            "video_id": self.video_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LocalMedia:
        try:
            mode = MediaMode(str(data.get("mode", MediaMode.AUDIO.value)))
        except ValueError:
            mode = MediaMode.AUDIO
        duration = data.get("duration")
        return cls(
            path=str(data.get("path", "")),
            title=str(data.get("title") or "Sans titre"),
            channel=str(data.get("channel", "")),
            duration=float(duration) if isinstance(duration, (int, float)) else None,
            thumbnail=data.get("thumbnail"),
            mode=mode,
            size_bytes=int(data.get("size_bytes", 0) or 0),
            created_at=float(data.get("created_at", 0.0) or 0.0),
            video_id=str(data.get("video_id", "")),
        )


@dataclass(frozen=True, slots=True)
class ResolvedStream:
    """A short-lived direct media URL returned by a source adapter.

    ``mode`` reports what the adapter could actually deliver: a video request
    falls back to audio when the source only offers a sound-only stream.
    ``audio_url`` is set when the picture and the sound are two separate
    streams (YouTube's DASH layout): mpv then plays ``url`` as the picture and
    attaches ``audio_url`` as its soundtrack.
    """

    url: str
    headers: dict[str, str] = field(default_factory=dict)
    expires_at: float | None = None
    mode: MediaMode = MediaMode.AUDIO
    audio_url: str | None = None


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
    mode: MediaMode = MediaMode.AUDIO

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
