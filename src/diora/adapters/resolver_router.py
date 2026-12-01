"""Route a track to the resolver that knows its source.

The playback service only knows one ``StreamResolver``. YouTube videos and
downloaded files are handled by ``YtDlpSource``; radio stations have a direct
URL and use their own tiny resolver. Keeping the choice here means neither
adapter has to know about the other.
"""

from __future__ import annotations

from diora.domain.models import MediaMode, ResolvedStream, Track
from diora.domain.ports import StreamResolver


class SourceRouter:
    def __init__(self, routes: dict[str, StreamResolver], fallback: StreamResolver) -> None:
        self._routes = dict(routes)
        self._fallback = fallback

    def resolve(self, track: Track, mode: MediaMode = MediaMode.AUDIO) -> ResolvedStream:
        resolver = self._routes.get(track.source, self._fallback)
        return resolver.resolve(track, mode)
