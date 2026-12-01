"""Feed use case: the connected account's recommendations and playlists.

Authenticated surfaces change slowly enough to cache them (a few minutes for the
home feed, longer for playlists), and they cost a network round trip, so they go
through ``TaskRunner`` like every other slow call. Results are published on the
bus; the view never talks to the Innertube adapter directly.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from diora.adapters.storage.cache import TtlCache
from diora.core.events import EventBus
from diora.core.tasks import TaskRunner
from diora.domain.models import Playlist, Track
from diora.domain.ports import FeedProvider

logger = logging.getLogger(__name__)

HOME_TTL = 10 * 60
PLAYLISTS_TTL = 30 * 60
PLAYLIST_TTL = 60 * 60
RELATED_TTL = 30 * 60
RELATED_LIMIT = 20


class FeedService:
    def __init__(
        self,
        provider: FeedProvider,
        runner: TaskRunner,
        bus: EventBus,
        cache: TtlCache,
        is_connected: Callable[[], bool],
        limit: int = 30,
    ) -> None:
        self._provider = provider
        self._runner = runner
        self._bus = bus
        self._cache = cache
        self._is_connected = is_connected
        self.limit = limit
        self._tokens: dict[str, int] = {
            "home": 0,
            "playlists": 0,
            "playlist": 0,
            "related": 0,
        }
        self._bus.subscribe("account.changed", self._on_account_changed)

    # --------------------------------------------------------------- commands
    def home(self, force: bool = False) -> None:
        if not self._ready("home", force):
            return
        cached = self._cache.get("home", HOME_TTL)
        if cached is not None and not force:
            self._bus.publish(
                "feed.home",
                tracks=[Track.from_dict(item) for item in cached],
                cached=True,
            )
            return
        token = self._next_token("home")
        self._bus.publish("feed.started", section="home")
        self._runner.submit(self._load_home, token, name="feed:home")

    def playlists(self, force: bool = False) -> None:
        if not self._ready("playlists", force):
            return
        cached = self._cache.get("playlists", PLAYLISTS_TTL)
        if cached is not None and not force:
            self._bus.publish(
                "feed.playlists",
                playlists=[Playlist.from_dict(item) for item in cached],
                cached=True,
            )
            return
        token = self._next_token("playlists")
        self._bus.publish("feed.started", section="playlists")
        self._runner.submit(self._load_playlists, token, name="feed:playlists")

    def playlist(self, playlist_id: str, title: str = "", force: bool = False) -> None:
        if not self._ready("playlist", force):
            return
        key = f"playlist::{playlist_id}"
        cached = self._cache.get(key, PLAYLIST_TTL)
        if cached is not None and not force:
            self._bus.publish(
                "feed.playlist",
                playlist_id=playlist_id,
                title=title,
                tracks=[Track.from_dict(item) for item in cached],
                cached=True,
            )
            return
        token = self._next_token("playlist")
        self._bus.publish("feed.started", section="playlist")
        self._runner.submit(
            self._load_playlist,
            playlist_id,
            title,
            token,
            name=f"feed:playlist:{playlist_id}",
        )

    def related(self, video_id: str, force: bool = False) -> None:
        """Load the suggestions for one video.

        Works signed out too, so unlike ``home`` this does not check the
        account. The request is tied to a single track: switching tracks bumps
        the token so a late answer for the previous one is dropped.
        """
        video_id = video_id.strip()
        if len(video_id) != 11:
            return
        key = f"related::{video_id}"
        cached = self._cache.get(key, RELATED_TTL)
        if cached is not None and not force:
            self._bus.publish(
                "feed.related",
                video_id=video_id,
                tracks=[Track.from_dict(item) for item in cached],
                cached=True,
            )
            return
        token = self._next_token("related")
        self._bus.publish("feed.started", section="related")
        self._runner.submit(self._load_related, video_id, token, name=f"feed:related:{video_id}")

    def clear_cache(self) -> None:
        for key in ("home", "playlists"):
            self._cache.delete(key)

    # ---------------------------------------------------------------- workers
    def _load_home(self, token: int) -> None:
        try:
            tracks = self._provider.home(self.limit)
        except Exception as exc:  # noqa: BLE001 - adapters raise DioraError
            self._fail("home", exc, token)
            return
        self._cache.set("home", [track.to_dict() for track in tracks])
        if token == self._tokens["home"]:
            self._bus.publish("feed.home", tracks=tracks, cached=False)

    def _load_playlists(self, token: int) -> None:
        try:
            playlists = self._provider.playlists(self.limit)
        except Exception as exc:  # noqa: BLE001
            self._fail("playlists", exc, token)
            return
        self._cache.set("playlists", [playlist.to_dict() for playlist in playlists])
        if token == self._tokens["playlists"]:
            self._bus.publish("feed.playlists", playlists=playlists, cached=False)

    def _load_playlist(self, playlist_id: str, title: str, token: int) -> None:
        try:
            tracks = self._provider.playlist_items(playlist_id, 100)
        except Exception as exc:  # noqa: BLE001
            self._fail("playlist", exc, token)
            return
        self._cache.set(f"playlist::{playlist_id}", [track.to_dict() for track in tracks])
        if token == self._tokens["playlist"]:
            self._bus.publish(
                "feed.playlist",
                playlist_id=playlist_id,
                title=title,
                tracks=tracks,
                cached=False,
            )

    def _load_related(self, video_id: str, token: int) -> None:
        try:
            tracks = self._provider.related(video_id, RELATED_LIMIT)
        except Exception as exc:  # noqa: BLE001
            self._fail("related", exc, token)
            return
        self._cache.set(f"related::{video_id}", [track.to_dict() for track in tracks])
        if token == self._tokens["related"]:
            self._bus.publish(
                "feed.related",
                video_id=video_id,
                tracks=tracks,
                cached=False,
            )

    # ---------------------------------------------------------------- helpers
    def _ready(self, section: str, force: bool) -> bool:
        if self._is_connected():
            return True
        if not force:
            logger.debug("Feed %s requested while signed out", section)
        return False

    def _next_token(self, section: str) -> int:
        self._tokens[section] += 1
        return self._tokens[section]

    def _fail(self, section: str, exc: Exception, token: int) -> None:
        message = str(exc) or "Impossible de charger cette page YouTube."
        logger.warning("Feed %s failed: %s", section, message)
        if token != self._tokens[section]:
            return
        self._bus.publish("feed.failed", section=section, message=message)
        # The related panel shows the error itself; a toast on every track would
        # be noisy when the network is down.
        if section != "related":
            self._bus.publish("toast", message=message, kind="error")

    def _on_account_changed(self, info) -> None:
        if not info.connected:
            self.clear_cache()
