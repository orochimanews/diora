"""Bridge between services (worker threads) and Tk (main thread).

Tk is not thread-safe: touching a widget from a yt-dlp thread crashes randomly.
Every service event is therefore pushed in a queue and replayed by a periodic
``root.after`` callback. This is the only place where that marshalling lives.
"""

from __future__ import annotations

import logging
import queue
import tkinter as tk
from collections.abc import Callable
from typing import Any

from diora.core.events import EventBus

logger = logging.getLogger(__name__)


class UiBridge:
    def __init__(self, root: tk.Misc, bus: EventBus, interval_ms: int = 30) -> None:
        self._root = root
        self._bus = bus
        self._interval = interval_ms
        self._queue: queue.Queue[tuple[Callable[..., None], dict[str, Any]]] = queue.Queue()
        self._unsubscribers: list[Callable[[], None]] = []
        self._after_id: str | None = None
        self._alive = True

    def on(self, topic: str, handler: Callable[..., None]) -> None:
        def forward(**payload: Any) -> None:
            self._queue.put((handler, payload))

        self._unsubscribers.append(self._bus.subscribe(topic, forward))

    def start(self) -> None:
        if self._after_id is None and self._alive:
            self._after_id = self._root.after(self._interval, self._drain)

    def stop(self) -> None:
        self._alive = False
        if self._after_id is not None:
            try:
                self._root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    def reset(self) -> None:
        """Drop every subscription, used when the whole UI is rebuilt."""
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def _drain(self) -> None:
        self._after_id = None
        if not self._alive:
            return
        while True:
            try:
                handler, payload = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                handler(**payload)
            except tk.TclError:
                # The widget was destroyed between the event and its delivery.
                logger.debug("Event dropped: widget no longer exists", exc_info=True)
            except Exception:  # noqa: BLE001
                logger.exception("UI event handler failed")
        self.start()
