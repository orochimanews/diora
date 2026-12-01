"""Radio Browser adapter: search public radio stations.

Radio Browser (radio-browser.info) is a community catalogue with a free JSON
API: no account, no key, no quota. Each station carries a ``url_resolved``
field, a direct stream URL that mpv can open as is, so playing a radio does not
need yt-dlp nor a stream resolution step.

Searching happens on station names, and can be narrowed with the catalogue's
country, language and tag filters. Because names do not cover everything, a
text query that returns few name matches is also searched as a tag ("jazz" finds
stations tagged jazz even when the word is not in their name).

The station URL is used as the ``Track.id``: it is what mpv needs to play, and
it keeps favourites usable even when a station disappears from the catalogue.
Duplicates are removed by URL because several catalogue entries often point at
the same stream.

Every failure becomes a French ``MediaSourceError``; a raw urllib traceback
never reaches the UI.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from diora.core.errors import MediaSourceError
from diora.domain.models import Track

logger = logging.getLogger(__name__)

API_ROOT = "https://all.api.radio-browser.info"
SEARCH_URL = f"{API_ROOT}/json/stations/search"
COUNTRIES_URL = f"{API_ROOT}/json/countries"
LANGUAGES_URL = f"{API_ROOT}/json/languages"
TAGS_URL = f"{API_ROOT}/json/tags"
USER_AGENT = "Diora/0.1 (+desktop radio player)"
MAX_TAGS = 3
COUNTRIES_LIMIT = 50
LANGUAGES_LIMIT = 50
TAGS_LIMIT = 50


class RadioBrowserClient:
    """Search the public Radio Browser catalogue."""

    def __init__(self, timeout: float = 12.0) -> None:
        self._timeout = timeout

    # ---------------------------------------------------------------- search
    def search(
        self,
        query: str,
        limit: int = 40,
        *,
        country: str = "",
        language: str = "",
        tag: str = "",
    ) -> list[Track]:
        query = " ".join(query.split())
        country = country.strip()
        language = language.strip()
        tag = tag.strip()
        limit = max(1, min(100, int(limit)))

        if query:
            tracks = self._search_page(
                limit,
                name=query,
                tag=tag,
                country=country,
                language=language,
            )
            # The global field should also find a genre entered as a tag. A
            # failing secondary request must not hide the name matches.
            if not tag and len(tracks) < limit:
                try:
                    tag_tracks = self._search_page(
                        limit,
                        tag=query,
                        country=country,
                        language=language,
                    )
                except MediaSourceError:
                    logger.warning("Radio tag fallback failed", exc_info=True)
                    tag_tracks = []
                tracks = _merge(tracks, tag_tracks, limit)
            return tracks
        # No text: filters alone, sorted by popularity. With no filter at all
        # this returns the most listened stations of the catalogue.
        return self._search_page(
            limit,
            tag=tag,
            country=country,
            language=language,
        )

    def countries(self, limit: int = COUNTRIES_LIMIT) -> list[str]:
        return self._names(COUNTRIES_URL, limit)

    def languages(self, limit: int = LANGUAGES_LIMIT) -> list[str]:
        return self._names(LANGUAGES_URL, limit)

    def tags(self, limit: int = TAGS_LIMIT) -> list[str]:
        return self._names(TAGS_URL, limit)

    # ------------------------------------------------------------------ http
    def _search_page(
        self,
        limit: int,
        *,
        name: str = "",
        tag: str = "",
        country: str = "",
        language: str = "",
    ) -> list[Track]:
        params: dict[str, str | int] = {
            "limit": limit,
            "hidebroken": "true",
            "order": "clickcount",
            "reverse": "true",
        }
        if name:
            params["name"] = name
        if tag:
            params["tag"] = tag
        if country:
            params["country"] = country
        if language:
            params["language"] = language
        payload = self._get_json(f"{SEARCH_URL}?{urllib.parse.urlencode(params)}")
        return parse_stations(payload, limit)

    def _names(self, endpoint: str, limit: int) -> list[str]:
        limit = max(1, min(500, int(limit)))
        params = urllib.parse.urlencode(
            {"order": "stationcount", "reverse": "true", "limit": limit}
        )
        payload = self._get_json(f"{endpoint}?{params}")
        if not isinstance(payload, list):
            raise MediaSourceError("Radio Browser a renvoyé une réponse inattendue.")
        names: list[str] = []
        for entry in payload:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "").strip()
            count = entry.get("stationcount")
            if not name or (isinstance(count, (int, float)) and count <= 0):
                continue
            names.append(name)
        return names

    def _get_json(self, url: str) -> Any:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                body = response.read(4_000_000).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            logger.warning("Radio Browser request failed with HTTP %s", exc.code)
            raise MediaSourceError(
                f"Radio Browser a répondu {exc.code}. Réessayez plus tard."
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logger.warning("Radio Browser unreachable: %s", exc)
            raise MediaSourceError(
                "Radio Browser est injoignable. Vérifiez votre connexion."
            ) from exc
        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise MediaSourceError("Radio Browser a renvoyé une réponse illisible.") from exc


def _merge(first: list[Track], second: list[Track], limit: int) -> list[Track]:
    tracks: list[Track] = []
    seen: set[str] = set()
    for track in (*first, *second):
        if track.id in seen:
            continue
        seen.add(track.id)
        tracks.append(track)
        if len(tracks) >= limit:
            break
    return tracks


def parse_stations(payload: Any, limit: int = 40) -> list[Track]:
    """Turn a Radio Browser response into playable tracks.

    Kept as a pure function so the JSON shape can be tested without a network.
    """
    if not isinstance(payload, list):
        raise MediaSourceError("Radio Browser a renvoyé une réponse inattendue.")

    tracks: list[Track] = []
    seen: set[str] = set()
    for entry in payload:
        if not isinstance(entry, dict):
            continue
        url = str(entry.get("url_resolved") or entry.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) or url in seen:
            continue
        title = str(entry.get("name") or "").strip() or "Radio sans nom"
        codec = str(entry.get("codec") or "").strip().lower()
        if entry.get("hls"):
            codec = "hls"
        tracks.append(
            Track(
                id=url,
                title=title,
                channel=_subtitle(entry),
                source="radio",
                thumbnail=str(entry.get("favicon") or "").strip() or None,
                codec=codec,
            )
        )
        seen.add(url)
        if len(tracks) >= max(1, int(limit)):
            break
    return tracks


def _subtitle(entry: dict[str, Any]) -> str:
    parts: list[str] = []
    country = str(entry.get("country") or entry.get("countrycode") or "").strip()
    if country:
        parts.append(country)
    tags = [
        tag.strip()
        for tag in str(entry.get("tags") or "").split(",")
        if tag.strip()
    ][:MAX_TAGS]
    if tags:
        parts.append(", ".join(tags))
    bitrate = entry.get("bitrate")
    if isinstance(bitrate, (int, float)) and bitrate > 0:
        parts.append(f"{int(bitrate)} kb/s")
    return " · ".join(parts)
