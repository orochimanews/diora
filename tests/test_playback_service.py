"""PlaybackService tests with a fake engine: no mpv, no network."""

from __future__ import annotations

from typing import Any

import pytest

from diora.adapters.storage.cache import TtlCache
from diora.adapters.storage.history_store import HistoryStore
from diora.adapters.storage.json_store import JsonStore
from diora.core.errors import StreamResolveError
from diora.domain.models import MediaMode, PlaybackStatus, ResolvedStream, Track
from diora.services.history_service import HistoryService
from diora.services.playback_service import PlaybackService
from tests.conftest import Recorder


class FakeEngine:
    def __init__(self, on_event) -> None:
        self.on_event = on_event
        self.calls: list[tuple[str, Any]] = []
        self.loaded_url: str | None = None
        self.loaded_start = 0.0
        self.auto_load = True

    def start(self) -> None:
        self.calls.append(("start", None))

    def load(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        start: float = 0.0,
        audio_url: str | None = None,
    ) -> None:
        self.calls.append(("load", url))
        self.loaded_url = url
        self.loaded_start = start
        self.loaded_audio_url = audio_url
        if self.auto_load:
            self.on_event("loaded", None)
            self.on_event("duration", 180.0)

    def play(self) -> None:
        self.calls.append(("play", None))

    def pause(self) -> None:
        self.calls.append(("pause", None))
        self.on_event("paused", True)

    def stop(self) -> None:
        self.calls.append(("stop", None))

    def seek(self, position: float) -> None:
        self.calls.append(("seek", position))

    def set_volume(self, volume: int) -> None:
        self.calls.append(("volume", volume))

    def set_mute(self, muted: bool) -> None:
        self.calls.append(("mute", muted))

    def start_recording(self, path: str) -> None:
        self.calls.append(("start_recording", path))

    def stop_recording(self) -> None:
        self.calls.append(("stop_recording", None))

    def close(self) -> None:
        self.calls.append(("close", None))


class FakeResolver:
    def __init__(self, fail: bool = False, video_available: bool = True) -> None:
        self.fail = fail
        self.video_available = video_available
        self.calls = 0
        self.modes: list[MediaMode] = []

    def resolve(self, track: Track, mode: MediaMode = MediaMode.AUDIO) -> ResolvedStream:
        self.calls += 1
        self.modes.append(mode)
        if self.fail:
            raise StreamResolveError("flux indisponible")
        delivered = mode if self.video_available else MediaMode.AUDIO
        return ResolvedStream(
            url=f"https://stream/{mode.value}/{track.id}",
            expires_at=9999999999,
            mode=delivered,
            audio_url=f"https://stream/{mode.value}-sound/{track.id}"
            if delivered is MediaMode.VIDEO
            else None,
        )


class _EngineRef(dict):
    """``holder["engine"]`` always reads the engine the service created first."""

    def __init__(self, engines: list[FakeEngine]) -> None:
        super().__init__()
        self._engines = engines

    def __getitem__(self, key):
        if key == "engine":
            return self._engines[0] if self._engines else None
        return self._engines


def build(tmp_path, bus, runner, resolver=None):
    engines: list[FakeEngine] = []
    surfaces: list[int | None] = []

    def factory(on_event, surface=None):
        surfaces.append(surface)
        engines.append(FakeEngine(on_event))
        return engines[-1]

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
    service.test_engines = engines  # type: ignore[attr-defined]
    service.test_surfaces = surfaces  # type: ignore[attr-defined]
    return service, _EngineRef(engines)


def test_play_marks_playing_and_records_history(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    track = Track(id="abc", title="Song", duration=180.0)

    service.play(track, [track], 0)

    assert service.state.status is PlaybackStatus.PLAYING
    assert service.state.track is not None and service.state.track.id == "abc"
    assert holder["engine"].loaded_url == "https://stream/audio/abc"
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
    assert service.toggle() is False
    assert service.state.status is status


def test_toggle_starts_the_kept_queue_after_stop(tmp_path, bus, runner):
    service, _holder = build(tmp_path, bus, runner)
    tracks = [Track(id="a", title="A"), Track(id="b", title="B")]
    service.play(tracks[0], tracks, 0)
    service.stop()

    assert service.toggle() is True
    assert service.state.track is not None and service.state.track.id == "a"


def test_video_mode_restarts_engine_with_surface_and_keeps_time(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    service.attach_surface(4242)
    track = Track(id="abc", title="Clip", duration=180.0)
    service.play(track, [track], 0)
    service.seek_absolute(30.0)

    service.set_mode(MediaMode.VIDEO)

    assert service.mode is MediaMode.VIDEO
    assert service.state.mode is MediaMode.VIDEO
    old, new = service.test_engines
    assert ("close", None) in old.calls
    assert service.test_surfaces == [None, 4242]
    assert new.loaded_url == "https://stream/video/abc"
    assert new.loaded_audio_url == "https://stream/video-sound/abc"
    assert new.loaded_start == 30.0


def test_audio_mode_gets_a_headless_engine(tmp_path, bus, runner):
    service, _holder = build(tmp_path, bus, runner)
    service.attach_surface(4242)
    service.play(Track(id="a", title="A"))

    assert service.test_surfaces == [None]


def test_each_mode_has_its_own_stream_cache_entry(tmp_path, bus, runner):
    resolver = FakeResolver()
    service, _holder = build(tmp_path, bus, runner, resolver)
    track = Track(id="abc", title="Clip")

    service.play(track)
    service.set_mode(MediaMode.VIDEO)
    service.set_mode(MediaMode.AUDIO)

    assert resolver.modes == [MediaMode.AUDIO, MediaMode.VIDEO]
    assert resolver.calls == 2


def test_video_without_picture_falls_back_to_audio(tmp_path, bus, runner):
    toasts = Recorder(bus, "toast")
    service, _holder = build(tmp_path, bus, runner, FakeResolver(video_available=False))
    service.attach_surface(4242)

    service.set_mode(MediaMode.VIDEO)
    service.play(Track(id="a", title="A"))

    assert toasts.last()["kind"] == "info"
    assert "audio" in toasts.last()["message"]


def test_paused_track_stays_paused_after_mode_switch(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    track = Track(id="a", title="A", duration=120.0)
    service.play(track, [track], 0)
    service.pause()
    service.set_mode(MediaMode.VIDEO)

    new = service.test_engines[-1]
    assert ("pause", None) in new.calls
    assert service.state.status is PlaybackStatus.PAUSED


def test_new_video_surface_rebuilds_the_engine(tmp_path, bus, runner):
    service, _holder = build(tmp_path, bus, runner)
    service.attach_surface(1111)
    service.set_mode(MediaMode.VIDEO)
    service.play(Track(id="a", title="A", duration=90.0))

    service.attach_surface(2222)

    assert [surface for surface in service.test_surfaces] == [1111, 2222]
    assert service.test_engines[-1].loaded_url == "https://stream/video/a"


def test_new_surface_does_not_interrupt_audio(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    service.attach_surface(1111)
    service.play(Track(id="a", title="A"))

    service.attach_surface(2222)

    assert service.test_surfaces == [None]
    assert len(service.test_engines) == 1
    assert holder["engine"].loaded_url == "https://stream/audio/a"


def test_recording_is_forwarded_to_the_engine(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    service.play(Track(id="radio", title="Jazz", source="radio"))

    path = tmp_path / "jazz.mp3"
    service.start_recording(path)

    assert service.is_recording
    assert service.recording_path == str(path)
    assert ("start_recording", str(path)) in holder["engine"].calls

    service.stop_recording()

    assert not service.is_recording
    assert ("stop_recording", None) in holder["engine"].calls


def test_switching_track_stops_the_recording(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    first = Track(id="radio", title="Jazz", source="radio")
    service.play(first)
    service.start_recording(tmp_path / "jazz.mp3")

    service.play(Track(id="other", title="Other", source="radio"))

    assert not service.is_recording
    assert ("stop_recording", None) in holder["engine"].calls


def test_live_radio_ignores_seek(tmp_path, bus, runner):
    service, holder = build(tmp_path, bus, runner)
    service.play(Track(id="radio", title="Jazz", source="radio"))

    service.seek_absolute(30.0)
    service.seek_relative(5.0)

    assert not [value for name, value in holder["engine"].calls if name == "seek"]
