"""PlaybackService tests with a fake engine: no mpv, no network."""

from __future__ import annotations

from typing import Any

import pytest

from diora.adapters.storage.cache import TtlCache
from diora.adapters.storage.history_store import HistoryStore
from diora.adapters.storage.json_store import JsonStore
from diora.core.errors import StreamResolveError
from diora.domain.models import PlaybackStatus, ResolvedStream, Track
from diora.services.history_service import HistoryService
from diora.services.playback_service import PlaybackService
from tests.conftest import Recorder


class FakeEngine:
    def __init__(self, on_event) -> None:
        self.on_event = on_event
        self.calls: list[tuple[str, Any]] = []
        self.loaded_url: str | None = None
        self.auto_load = True

    def start(self) -> None:
        self.calls.append(("start", None))

    def load(self, url: str, headers: dict[str, str] | None = None) -> None:
        self.calls.append(("load", url))
        self.loaded_url = url
        if self.auto_load:
            self.on_event("loaded", None)
            self.on_event("duration", 180.0)

    def play(self) -> None:
        self.calls.append(("play", None))

    def pause(self) -> None:
        self.calls.append(("pause", None))

    def stop(self) -> None:
        self.calls.append(("stop", None))

    def seek(self, position: float) -> None:
        self.calls.append(("seek", position))

    def set_volume(self, volume: int) -> None:
        self.calls.append(("volume", volume))

    def set_mute(self, muted: bool) -> None:
        self.calls.append(("mute", muted))

    def close(self) -> None:
        self.calls.append(("close", None))


class FakeResolver:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls = 0

    def resolve(self, track: Track) -> ResolvedStream:
        self.calls += 1
        if self.fail:
            raise StreamResolveError("flux indisponible")
        return ResolvedStream(url=f"https://stream/{track.id}", expires_at=9999999999)


def build(tmp_path, bus, runner, resolver=None):
    engine_holder: dict[str, FakeEngine] = {}

    def factory(on_event):
        engine_holder["engine"] = FakeEngine(on_event)
        return engine_holder["engine"]

    history = HistoryService(HistoryStore(JsonStore(tmp_path / "history.json")), bus)
    service = PlaybackService(
        engine_factory=factory,
        resolver=resolver or FakeResolver(),
        runner=runner,
        bus=bus,
        history=history,
        cache=TtlCache(JsonStore(tmp_path / "cache.json")),
        volume=60,
    )
    service.test_history = history  # type: ignore[attr-defined]
    return service, engine_holder


def test_play_marks_playing_and_records_history(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    track = Track(id="abc", title="Song", duration=180.0)

    service.play(track, [track], 0)

    assert service.state.status is PlaybackStatus.PLAYING
    assert service.state.track is not None and service.state.track.id == "abc"
    assert holder["engine"].loaded_url == "https://stream/abc"
    assert len(service.test_history.recent()) == 1


def test_stream_cache_avoids_second_resolve(tmp_path, bus, runner):
    resolver = FakeResolver()
    service, _holder = build(tmp_path, bus, runner, resolver)
    track = Track(id="abc", title="Song")

    service.play(track)
    service.play(track)

    assert resolver.calls == 1


def test_next_and_previous(tmp_path, bus, runner):
    service, _holder = build(tmp_path, bus, runner)
    tracks = [Track(id=str(index), title=f"T{index}") for index in range(3)]
    service.play(tracks[0], tracks, 0)
    service.next()
    assert service.state.track.id == "1"
    service.previous()
    assert service.state.track.id == "0"


def test_autoplay_on_end(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    tracks = [Track(id="a", title="A"), Track(id="b", title="B")]
    service.play(tracks[0], tracks, 0)

    holder["engine"].on_event("ended", None)

    assert service.state.track.id == "b"


def test_pause_and_toggle(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    service.play(Track(id="a", title="A"))
    service.pause()
    assert service.state.status is PlaybackStatus.PAUSED
    assert ("pause", None) in holder["engine"].calls
    holder["engine"].on_event("paused", True)
    service.toggle()
    assert service.state.status is PlaybackStatus.PLAYING


def test_volume_is_clamped_and_forwarded(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    service.play(Track(id="a", title="A"))
    service.set_volume(150)
    assert service.state.volume == 100
    assert ("volume", 100) in holder["engine"].calls


def test_resolve_failure_sets_error_and_toast(tmp_path, bus, runner):
    toasts = Recorder(bus, "toast")
    service, _holder = build(tmp_path, bus, runner, FakeResolver(fail=True))

    service.play(Track(id="a", title="A"))

    assert service.state.status is PlaybackStatus.ERROR
    assert service.state.error == "flux indisponible"
    assert toasts.last()["kind"] == "error"


def test_stop_clears_state(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    service.play(Track(id="a", title="A"))
    service.stop()
    assert service.state.status is PlaybackStatus.IDLE
    assert service.state.track is None
    assert ("stop", None) in holder["engine"].calls


def test_seek_is_clamped_to_duration(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    service.play(Track(id="a", title="A", duration=180.0))
    service.seek_absolute(500)
    seeks = [value for name, value in holder["engine"].calls if name == "seek"]
    assert seeks and seeks[-1] <= 180.0


@pytest.mark.parametrize("status", [PlaybackStatus.IDLE])
def test_idle_toggle_without_queue_does_nothing(tmp_path, bus, runner, status):
    service, _holder = build(tmp_path, bus, runner)
    service.toggle()
    assert service.state.status is status
