"""The one system-wide shortcut: play/pause even in another window.

The listener runs on its own thread; it publishes a bus fact instead of calling
playback directly, so the toggle still happens on the Tk main thread through
``UiBridge``.
"""

from __future__ import annotations

import logging

from diora.core.events import EventBus
from diora.core.keycombos import normalize
from diora.domain.ports import HotkeyListener

logger = logging.getLogger(__name__)


class GlobalHotkeyService:
    TOPIC = "hotkey.play_pause"

    def __init__(self, listener: HotkeyListener, bus: EventBus) -> None:
        self._listener = listener
        self._bus = bus
        self._combo = ""

    @property
    def combo(self) -> str:
        return self._combo

    @property
    def error(self) -> str | None:
        return self._listener.error

    def apply(self, combo: str) -> str | None:
        """Register ``combo`` (no-op if unchanged) and return the error, if any."""
        combo = normalize(combo)
        if combo == self._combo:
            return self.error
        self._listener.stop()
        self._combo = combo
        if not combo:
            return None
        self._listener.start(combo, self._pressed)
        if self.error:
            logger.warning("Global hotkey unavailable: %s", self.error)
        return self.error

    def shutdown(self) -> None:
        self._combo = ""
        self._listener.stop()

    def _pressed(self) -> None:
        self._bus.publish(self.TOPIC)
