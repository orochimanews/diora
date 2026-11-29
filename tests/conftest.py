"""Shared test helpers (no Tk, no network)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diora.core.events import EventBus  # noqa: E402


class InlineRunner:
    """Executes submitted work immediately, so tests stay deterministic."""

    def submit(self, fn, *args, name: str = "task", **kwargs):
        fn(*args, **kwargs)
        return None

    def shutdown(self, wait: bool = False) -> None:
        return None


@pytest.fixture()
def bus() -> EventBus:
    return EventBus()


@pytest.fixture()
def runner() -> InlineRunner:
    return InlineRunner()


class Recorder:
    """Collects events published on the bus."""

    def __init__(self, bus: EventBus, topic: str) -> None:
        self.events: list[dict] = []
        bus.subscribe(topic, lambda **payload: self.events.append(payload))

    def last(self) -> dict:
        return self.events[-1] if self.events else {}
