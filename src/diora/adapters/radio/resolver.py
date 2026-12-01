"""Direct-stream resolver for radio stations.

A radio ``Track`` already carries its stream URL as its id: there is nothing to
resolve, no page to parse and no yt-dlp call. This adapter exists only to fit
the ``StreamResolver`` port used by ``PlaybackService``.
"""

from __future__ import annotations

import time

from diora.core.errors import StreamResolveError
from diora.domain.models import MediaMode, ResolvedStream, Track

STREAM_TTL = 24 * 60 * 60


class RadioStreamResolver:
    def resolve(self, track: Track, mode: MediaMode = MediaMode.AUDIO) -> ResolvedStream:
        url = track.watch_url.strip()
        if not url.startswith(("http://", "https://")):
            raise StreamResolveError("Cette radio n'a pas d'adresse de flux valide.")
        # A radio is live sound only: even in video mode mpv gets the audio
        # stream, and PlaybackService reports the audio fallback to the user.
        return ResolvedStream(
            url=url,
            expires_at=time.time() + STREAM_TTL,
            mode=MediaMode.AUDIO,
        )
