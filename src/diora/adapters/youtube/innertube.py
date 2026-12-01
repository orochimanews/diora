"""YouTube surfaces through the Innertube ``browse`` and ``next`` endpoints.

Search and stream resolution stay anonymous (ADR-003: authenticated playback
gets SABR-only formats). The home feed and saved playlists are the opposite:
they only exist for a signed-in session, so this client *does* send the account
cookies, with the same SAPISIDHASH signature the account check already uses.
The "watch next" column (``next``) is public, so it works signed out and uses
the cookies only to personalise the suggestions.

The JSON shape is handled by ``innertube_parse`` (pure functions, unit tested
without a network). This module only builds requests and turns failures into
French, actionable ``MediaSourceError`` messages.
"""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from diora.adapters.youtube.cookies import (
    INNERTUBE_KEY,
    USER_AGENT,
    Cookie,
    _authorization_header,
    _is_fresh,
    load_cookies,
)
from diora.adapters.youtube.innertube_parse import _parse_playlists, _parse_videos
from diora.core.errors import MediaSourceError
from diora.domain.models import Playlist, Track

logger = logging.getLogger(__name__)

YOUTUBE_HOME = "https://www.youtube.com/"
BROWSE_ENDPOINT = "https://www.youtube.com/youtubei/v1/browse"
NEXT_ENDPOINT = "https://www.youtube.com/youtubei/v1/next"
HOME_FEED = "FEwhat_to_watch"
PLAYLISTS_FEED = "FEplaylist_aggregation"
# Only used if the homepage cannot be read at request time.
DEFAULT_CLIENT_VERSION = "2.20240726.00.00"


class InnertubeClient:
    """Home feed and saved playlists for the connected account."""

    def __init__(self, cookies_file: Path | None = None, timeout: float = 15.0) -> None:
        self._cookies_file = cookies_file
        self._timeout = timeout
        self._api_key: str | None = None
        self._client_version: str | None = None

    # ------------------------------------------------------------------ feed
    def home(self, limit: int = 30) -> list[Track]:
        return _parse_videos(self._browse(HOME_FEED), limit)

    def playlists(self, limit: int = 50) -> list[Playlist]:
        return _parse_playlists(self._browse(PLAYLISTS_FEED), limit)

    def playlist_items(self, playlist_id: str, limit: int = 100) -> list[Track]:
        playlist_id = playlist_id.strip()
        if not playlist_id:
            return []
        return _parse_videos(self._browse(f"VL{playlist_id}"), limit)

    def related(self, video_id: str, limit: int = 20) -> list[Track]:
        """Videos YouTube suggests after ``video_id`` (the "watch next" column).

        This is public content: the request works signed out. Cookies are still
        sent when the account is connected, which makes the suggestions
        personalised, but their absence is not an error.
        """
        video_id = video_id.strip()
        if len(video_id) != 11:
            return []
        return _parse_videos(self._next(video_id), limit)

    # ------------------------------------------------------------------ http
    def _browse(self, browse_id: str) -> dict[str, Any]:
        cookies = self._cookies()
        if not self._signed_in(cookies):
            raise MediaSourceError(
                "Connectez-vous à votre compte YouTube pour voir vos recommandations "
                "et vos playlists."
            )
        return self._post(BROWSE_ENDPOINT, {"browseId": browse_id}, cookies, signed_in=True)

    def _next(self, video_id: str) -> dict[str, Any]:
        return self._post(NEXT_ENDPOINT, {"videoId": video_id}, self._cookies(), signed_in=False)

    def _post(
        self,
        endpoint: str,
        command: dict[str, Any],
        cookies: list[Cookie],
        *,
        signed_in: bool,
    ) -> dict[str, Any]:
        key, version = self._client_config()
        payload = {
            "context": {
                "client": {
                    "clientName": "WEB",
                    "clientVersion": version,
                    "hl": "fr",
                    "gl": "FR",
                    "userAgent": USER_AGENT,
                },
                "user": {"lockedSafetyMode": False},
                "request": {"useSsl": True},
            },
            **command,
        }
        request = urllib.request.Request(
            f"{endpoint}?key={key}&prettyPrint=false",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers=self._headers(cookies),
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                body = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            logger.warning("Innertube %s failed with HTTP %s", endpoint, exc.code)
            if exc.code in (401, 403):
                if signed_in:
                    raise MediaSourceError(
                        "YouTube a refusé la requête. Reconnectez votre compte depuis l'onglet Compte."
                    ) from exc
                raise MediaSourceError("YouTube a refusé la requête. Réessayez plus tard.") from exc
            raise MediaSourceError(f"YouTube a répondu {exc.code}. Réessayez plus tard.") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logger.warning("Innertube %s unreachable: %s", endpoint, exc)
            raise MediaSourceError("YouTube est injoignable. Vérifiez votre connexion.") from exc

        try:
            data = json.loads(body)
        except json.JSONDecodeError as exc:
            raise MediaSourceError("YouTube a renvoyé une réponse illisible.") from exc
        if not isinstance(data, dict):
            raise MediaSourceError("YouTube a renvoyé une réponse inattendue.")
        return data

    def _headers(self, cookies: list[Cookie]) -> dict[str, str]:
        header = "; ".join(
            f"{cookie.name}={cookie.value}"
            for cookie in cookies
            if cookie.matches("www.youtube.com") and _is_fresh(cookie)
        )
        headers = {
            "Content-Type": "application/json",
            "Accept-Language": "fr-FR,fr;q=0.9",
            "User-Agent": USER_AGENT,
            "X-Origin": "https://www.youtube.com",
            "Origin": "https://www.youtube.com",
            "Referer": YOUTUBE_HOME,
        }
        if header:
            headers["Cookie"] = header
        sapisid = next(
            (cookie.value for cookie in cookies if cookie.name == "SAPISID" and _is_fresh(cookie)),
            "",
        )
        if sapisid:
            headers["Authorization"] = _authorization_header(sapisid)
            headers["X-Goog-AuthUser"] = "0"
        return headers

    def _cookies(self) -> list[Cookie]:
        if self._cookies_file is None or not self._cookies_file.is_file():
            return []
        return load_cookies(self._cookies_file)

    @staticmethod
    def _signed_in(cookies: list[Cookie]) -> bool:
        return any(cookie.name == "SAPISID" and _is_fresh(cookie) for cookie in cookies)

    def _client_config(self) -> tuple[str, str]:
        """Read the web client version and API key from the YouTube homepage.

        Hardcoding them would age badly: YouTube rejects requests from old client
        versions. One anonymous fetch per session is enough; the constants are a
        fallback when the page cannot be read.
        """
        if self._api_key and self._client_version:
            return self._api_key, self._client_version
        key, version = INNERTUBE_KEY, DEFAULT_CLIENT_VERSION
        try:
            request = urllib.request.Request(
                YOUTUBE_HOME,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept-Language": "fr-FR,fr;q=0.9",
                },
            )
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                html = response.read(800_000).decode("utf-8", errors="replace")
            found_version = re.search(r'"INNERTUBE_CLIENT_VERSION"\s*:\s*"([^"]+)"', html)
            found_key = re.search(r'"INNERTUBE_API_KEY"\s*:\s*"([^"]+)"', html)
            if found_version:
                version = found_version.group(1)
            if found_key:
                key = found_key.group(1)
        except (urllib.error.URLError, TimeoutError, OSError):
            logger.debug("Cannot read the YouTube client config, using fallbacks", exc_info=True)
        self._api_key, self._client_version = key, version
        return key, version
