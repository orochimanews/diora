"""Small cover images for tracks, fetched from YouTube's image CDN.

A row only needs a handful of pixels, so the requested image is normalised to a
320x180 JPEG: about ten kilobytes on disk, quick to decode, and independent of
the size the API happens to advertise. The download is optional and only runs
when the user turns thumbnails on.

Failures are expected here (age-restricted art, removed video) and become a
``MediaSourceError`` like any other adapter error; the service logs them at
debug level because missing art must never disturb playback.
"""

from __future__ import annotations

import io
import logging
import urllib.error
import urllib.request

from PIL import Image

from diora.adapters.youtube.cookies import USER_AGENT
from diora.core.errors import MediaSourceError
from diora.domain.models import Track

logger = logging.getLogger(__name__)

THUMBNAIL_WIDTH = 320
THUMBNAIL_HEIGHT = 180
MAX_BYTES = 2_000_000


class ThumbnailDownloader:
    """Fetch and normalise one track thumbnail."""

    def __init__(self, timeout: float = 8.0) -> None:
        self._timeout = timeout

    @staticmethod
    def url_for(track: Track) -> str:
        url = track.thumbnail or ""
        if not url and track.source == "youtube" and track.id:
            # Deterministic fallback for old cache entries that predate the
            # ``thumbnail`` field. mqdefault.jpg is always 320x180.
            url = f"https://i.ytimg.com/vi/{track.id}/mqdefault.jpg"
        if url.startswith("//"):
            url = "https:" + url
        return url

    def download(self, track: Track) -> bytes:
        url = self.url_for(track)
        if not url:
            raise MediaSourceError("Aucune miniature pour cette piste.")
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "image/*"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                data = response.read(MAX_BYTES + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logger.debug("Thumbnail download failed for %s: %s", track.id, exc)
            raise MediaSourceError("Miniature indisponible.") from exc
        if len(data) > MAX_BYTES:
            raise MediaSourceError("Miniature trop volumineuse.")
        return _normalise(data)


def _normalise(data: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as image:
            picture = image.convert("RGB")
            picture.thumbnail((THUMBNAIL_WIDTH, THUMBNAIL_HEIGHT))
            buffer = io.BytesIO()
            picture.save(buffer, format="JPEG", quality=82, optimize=True)
        return buffer.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise MediaSourceError("Miniature illisible.") from exc
