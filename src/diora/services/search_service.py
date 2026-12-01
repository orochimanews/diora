"""Search use case: caching, background execution, event publication."""

from __future__ import annotations

import logging

from diora.adapters.storage.cache import TtlCache
from diora.core.events import EventBus
from diora.core.tasks import TaskRunner
from diora.domain.models import Track
from diora.domain.ports import SearchProvider

logger = logging.getLogger(__name__)


class SearchService:
    def __init__(
        self,
        provider: SearchProvider,
        runner: TaskRunner,
        bus: EventBus,
        cache: TtlCache,
        limit: int = 25,
    ) -> None:
        self._provider = provider
        self._runner = runner
        self._bus = bus
        self._cache = cache
        self.limit = limit
        self._token = 0

    def search(self, query: str) -> None:
        query = " ".join(query.split())
        if not query:
            self._bus.publish("search.completed", query="", tracks=[])
            return

        self._token += 1
        token = self._token
        # "search2" busts the cache written by builds that also stored the
        # channel cards returned by yt-dlp (they cannot be played).
        cache_key = f"search2::{self.limit}::{query.casefold()}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            tracks = [Track.from_dict(item) for item in cached]
            logger.debug("Search cache hit for %r (%d results)", query, len(tracks))
            self._bus.publish("search.completed", query=query, tracks=tracks, cached=True)
            return

        self._bus.publish("search.started", query=query)
        self._runner.submit(
            self._run_search,
            query,
            cache_key,
            token,
            name=f"search:{query}",
        )

    def _run_search(self, query: str, cache_key: str, token: int) -> None:
        try:
            tracks = self._provider.search(query, self.limit)
        except Exception as exc:  # noqa: BLE001 - adapters raise DioraError with a message
            message = str(exc) or "La recherche a echoue."
            logger.warning("Search failed: %s", message)
            if token == self._token:
                self._bus.publish("search.failed", query=query, message=message)
                self._bus.publish("toast", message=message, kind="error")
            return

        self._cache.set(cache_key, [track.to_dict() for track in tracks])
        if token != self._token:
            logger.debug("Discarding stale search results for %r", query)
            return
        self._bus.publish("search.completed", query=query, tracks=tracks, cached=False)

    def clear_cache(self) -> None:
        self._cache.clear()
