"""Parsers for the Innertube ``browse`` responses.

YouTube returns a deeply nested tree of ``*Renderer`` objects and renames them
regularly (``videoRenderer`` today, ``lockupViewModel`` tomorrow). Rather than
pinning one exact path, these parsers walk the tree and understand every shape
known so far. They are pure functions: no network, no I/O, easy to unit test.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from diora.domain.models import Playlist, Track, pick_thumbnail

_VIDEO_RENDERERS = (
    "videoRenderer",
    "gridVideoRenderer",
    "compactVideoRenderer",
    "playlistVideoRenderer",
    "reelItemRenderer",
)
_PLAYLIST_RENDERERS = ("gridPlaylistRenderer", "playlistRenderer", "compactPlaylistRenderer")
_PLAYLIST_NOISE = (
    "privée",
    "publique",
    "non répertoriée",
    "playlist",
    "mise à jour",
    "afficher",
    "voir la",
)


def _walk(node: Any) -> Iterator[dict[str, Any]]:
    """Yield every dict of a JSON tree, in document order."""
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def _text(node: Any) -> str:
    """Read Tk-style YouTube text nodes: ``simpleText``, ``runs`` or ``content``."""
    if isinstance(node, str):
        return node.strip()
    if not isinstance(node, dict):
        return ""
    for key in ("simpleText", "content"):
        value = node.get(key)
        if isinstance(value, str):
            return value.strip()
    runs = node.get("runs")
    if isinstance(runs, list):
        joined = "".join(str(run.get("text", "")) for run in runs if isinstance(run, dict))
        return joined.strip()
    value = node.get("text")
    if isinstance(value, (str, dict)):
        return _text(value)
    return ""


def _seconds(text: str) -> float | None:
    """Turn ``12:34`` or ``1:02:03`` into seconds; ``None`` for ``LIVE``."""
    text = text.strip()
    if not text or not re.fullmatch(r"\d+(?::\d{1,2}){1,2}", text.replace("\u00a0", "")):
        return None
    total = 0
    for part in text.replace("\u00a0", "").split(":"):
        total = total * 60 + int(part)
    return float(total)


def _count(text: str) -> int:
    match = re.search(r"\d[\d\s\u00a0\u202f]*", text)
    if not match:
        return 0
    digits = re.sub(r"\D", "", match.group(0))
    return int(digits) if digits else 0


def _metadata_parts(meta: dict[str, Any]) -> list[str]:
    container = meta.get("metadata")
    if not isinstance(container, dict):
        return []
    rows = container.get("contentMetadataViewModel", {}).get("metadataRows", [])
    if not isinstance(rows, list):
        return []
    parts: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        for part in row.get("metadataParts", []):
            if not isinstance(part, dict):
                continue
            text = _text(part.get("text"))
            if text:
                parts.append(text)
    return parts


def _lockup_id(vm: dict[str, Any]) -> str:
    for key in ("contentId", "targetId"):
        value = vm.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def _lockup_duration(vm: dict[str, Any]) -> float | None:
    """Read the duration badge of a ``lockupViewModel``.

    YouTube has moved this badge between two containers over time
    (``thumbnailOverlayBadgeViewModel`` and ``thumbnailBottomOverlayViewModel``);
    both are accepted.
    """
    overlays = vm.get("contentImage", {}).get("thumbnailViewModel", {}).get("overlays", [])
    for overlay in overlays if isinstance(overlays, list) else []:
        if not isinstance(overlay, dict):
            continue
        containers = (
            overlay.get("thumbnailBottomOverlayViewModel", {}),
            overlay.get("thumbnailOverlayBadgeViewModel", {}),
        )
        for container in containers:
            if not isinstance(container, dict):
                continue
            badges = container.get("badges") or container.get("thumbnailBadges") or []
            for badge in badges if isinstance(badges, list) else []:
                if not isinstance(badge, dict):
                    continue
                seconds = _seconds(_text(badge.get("thumbnailBadgeViewModel", {}).get("text")))
                if seconds is not None:
                    return seconds
    return None


# --------------------------------------------------------------------- videos
def _video_from_renderer(renderer: dict[str, Any]) -> Track | None:
    video_id = str(renderer.get("videoId") or "")
    if len(video_id) != 11:
        return None
    title = _text(renderer.get("title")) or _text(renderer.get("headline"))
    channel = (
        _text(renderer.get("ownerText"))
        or _text(renderer.get("longBylineText"))
        or _text(renderer.get("shortBylineText"))
    )
    duration = _seconds(_text(renderer.get("lengthText")))
    if duration is None:
        for overlay in renderer.get("thumbnailOverlays") or []:
            if not isinstance(overlay, dict):
                continue
            status = overlay.get("thumbnailOverlayTimeStatusRenderer", {})
            duration = _seconds(_text(status.get("text")))
            if duration is not None:
                break
    return Track(
        id=video_id,
        title=title or "Sans titre",
        channel=channel,
        duration=duration,
        source="youtube",
        thumbnail=pick_thumbnail(renderer.get("thumbnail")),
    )


def _video_from_lockup(vm: dict[str, Any]) -> Track | None:
    content_type = str(vm.get("contentType") or "")
    if content_type and content_type != "LOCKUP_CONTENT_TYPE_VIDEO":
        return None
    metadata = vm.get("metadata", {})
    # Promoted cards share the lockup shape but have no playable metadata.
    if isinstance(metadata, dict) and metadata.get("feedAdMetadataViewModel"):
        return None
    video_id = _lockup_id(vm)
    if len(video_id) != 11:
        return None
    meta = metadata.get("lockupMetadataViewModel", {}) if isinstance(metadata, dict) else {}
    if not isinstance(meta, dict):
        meta = {}
    title = _text(meta.get("title"))
    if not title:
        return None
    parts = _metadata_parts(meta)
    return Track(
        id=video_id,
        title=title,
        channel=parts[0] if parts else "",
        duration=_lockup_duration(vm),
        source="youtube",
        thumbnail=pick_thumbnail(vm.get("contentImage")),
    )


def _parse_videos(data: Any, limit: int) -> list[Track]:
    tracks: list[Track] = []
    seen: set[str] = set()
    for node in _walk(data):
        track: Track | None = None
        for key in _VIDEO_RENDERERS:
            renderer = node.get(key)
            if isinstance(renderer, dict):
                track = _video_from_renderer(renderer)
                break
        if track is None:
            lockup = node.get("lockupViewModel")
            if isinstance(lockup, dict):
                track = _video_from_lockup(lockup)
        if track is None or not track.id or track.id in seen:
            continue
        seen.add(track.id)
        tracks.append(track)
        if len(tracks) >= limit:
            break
    return tracks


# ------------------------------------------------------------------ playlists
def _playlist_owner(parts: list[str]) -> str:
    """The owner name, skipping visibility/type/date parts of the lockup."""
    for part in parts:
        lowered = part.lower()
        if not any(lowered.startswith(noise) for noise in _PLAYLIST_NOISE):
            return part
    return ""


def _playlist_from_renderer(renderer: dict[str, Any]) -> Playlist | None:
    playlist_id = str(renderer.get("playlistId") or "")
    if not playlist_id:
        return None
    count_text = _text(renderer.get("videoCountText")) or _text(renderer.get("videoCountShortText"))
    if not count_text and renderer.get("videoCount") is not None:
        count_text = str(renderer.get("videoCount"))
    return Playlist(
        id=playlist_id,
        title=_text(renderer.get("title")) or "Sans titre",
        channel=(
            _text(renderer.get("shortBylineText"))
            or _text(renderer.get("longBylineText"))
            or _text(renderer.get("ownerText"))
        ),
        count=_count(count_text),
    )


def _playlist_from_lockup(vm: dict[str, Any]) -> Playlist | None:
    content_type = str(vm.get("contentType") or "")
    if content_type and content_type != "LOCKUP_CONTENT_TYPE_PLAYLIST":
        return None
    playlist_id = _lockup_id(vm)
    if not playlist_id:
        return None
    meta = vm.get("metadata", {}).get("lockupMetadataViewModel", {})
    if not isinstance(meta, dict):
        meta = {}
    title = _text(meta.get("title"))
    if not title:
        return None
    parts = _metadata_parts(meta)
    count = next(
        (_count(part) for part in parts if "vidéo" in part.lower() or "video" in part.lower()),
        0,
    )
    return Playlist(
        id=playlist_id,
        title=title,
        channel=_playlist_owner(parts),
        count=count,
    )


def _parse_playlists(data: Any, limit: int) -> list[Playlist]:
    playlists: list[Playlist] = []
    seen: set[str] = set()
    for node in _walk(data):
        playlist: Playlist | None = None
        for key in _PLAYLIST_RENDERERS:
            renderer = node.get(key)
            if isinstance(renderer, dict):
                playlist = _playlist_from_renderer(renderer)
                break
        if playlist is None:
            lockup = node.get("lockupViewModel")
            if isinstance(lockup, dict):
                playlist = _playlist_from_lockup(lockup)
        if playlist is None or not playlist.id or playlist.id in seen:
            continue
        seen.add(playlist.id)
        playlists.append(playlist)
        if len(playlists) >= limit:
            break
    return playlists
