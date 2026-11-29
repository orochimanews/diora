"""A tiny, thread-safe publish/subscribe bus.

Services publish facts ("player.track_changed", "search.results", ...) and the
UI subscribes to them. This is what keeps the UI decoupled from yt-dlp, mpv and
the storage layer: replacing a source never touches a view.

Handlers run on the thread that called :meth:`publish`. UI handlers must not
touch Tk widgets from a worker thread, so the UI subscribes through
``diora.ui.bridge.UiBridge`` which re-dispatches events on the Tk main loop.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

Handler = Callable[..., None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = {}
        self._lock = threading.RLock()

    def subscribe(self, topic: str, handler: Handler) -> Callable[[], None]:
        """Register ``handler`` for ``topic`` and return an unsubscribe callable."""
        with self._lock:
            self._handlers.setdefault(topic, []).append(handler)

        def unsubscribe() -> None:
            with self._lock:
                handlers = self._handlers.get(topic, [])
                if handler in handlers:
                    handlers.remove(handler)

        return unsubscribe

    def publish(self, topic: str, **payload: Any) -> None:
        """Call every handler registered for ``topic``.

        A failing handler is logged and never prevents the others from running.
        """
        with self._lock:
            handlers = list(self._handlers.get(topic, ()))
        for handler in handlers:
            try:
                handler(**payload)
            except Exception:  # noqa: BLE001 - one bad listener must not break the app
                logger.exception("Event handler failed for topic %s", topic)

    def clear(self) -> None:
        with self._lock:
            self._handlers.clear()
