"""Playback use case: queue, state machine, stream resolution.

This is the only place that knows how a track becomes sound. The UI just calls
``toggle()``, ``next()`` and friends and re-renders on ``player.state`` events.
The engine (mpv) is created lazily, on the first play, so an idle Diora uses no
audio process at all.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence

from diora.adapters.storage.cache import TtlCache
from diora.core.events import EventBus
from diora.core.tasks import TaskRunner
from diora.domain.models import PlaybackState, PlaybackStatus, ResolvedStream, Track
from diora.domain.ports import AudioEngine, StreamResolver
from diora.services.history_service import HistoryService

logger = logging.getLogger(__name__)

STREAM_CACHE_TTL = 5 * 60 * 60
EngineFactory = Callable[[Callable[[str, object], None]], AudioEngine]


class PlaybackService:
    def __init__(
        self,
        engine_factory: EngineFactory,
        resolver: StreamResolver,
        runner: TaskRunner,
        bus: EventBus,
        history: HistoryService,
        cache: TtlCache,
        volume: int = 70,
        seek_seconds: int = 5,
        autoplay_next: bool = True,
    ) -> None:
        self._engine_factory = engine_factory
        self._resolver = resolver
        self._runner = runner
        self._bus = bus
        self._history = history
        self._cache = cache
        self._engine: AudioEngine | None = None
        self._engine_lock = threading.Lock()
        self._lock = threading.RLock()
        self._queue: list[Track] = []
        self._index = -1
        self._generation = 0
        self._recorded = False
        self._mpv_paused = False
        self._state = PlaybackState(volume=max(0, min(100, int(volume))))
        self.seek_seconds = max(1, int(seek_seconds))
        self.autoplay_next = autoplay_next

    # --------------------------------------------------------------- getters
    @property
    def state(self) -> PlaybackState:
        with self._lock:
            return self._state

    @property
    def queue(self) -> list[Track]:
        with self._lock:
            return list(self._queue)

    @property
    def engine_started(self) -> bool:
        return self._engine is not None

    # --------------------------------------------------------------- commands
    def play(self, track: Track, queue: Sequence[Track] | None = None, index: int | None = None) -> None:
        with self._lock:
            if queue is not None:
                self._queue = list(queue)
                self._index = index if index is not None else _index_of(self._queue, track)
            elif track not in self._queue:
                self._queue = [track]
                self._index = 0
            else:
                self._index = _index_of(self._queue, track)
            self._generation += 1
            generation = self._generation
            self._state = self._state.evolve(
                status=PlaybackStatus.LOADING,
                track=track,
                position=0.0,
                duration=track.duration or 0.0,
                error=None,
            )
            self._recorded = False
        self._publish_state()
        self._runner.submit(self._start_track, track, generation, name=f"play:{track.id}")

    def play_at(self, index: int) -> None:
        with self._lock:
            if not 0 <= index < len(self._queue):
                return
            track = self._queue[index]
        self.play(track, self.queue, index)

    def toggle(self) -> None:
        state = self.state
        if state.status is PlaybackStatus.PLAYING:
            self.pause()
        elif state.status is PlaybackStatus.PAUSED:
            self.resume()
        elif state.status is PlaybackStatus.ERROR and state.track is not None:
            self.play(state.track, self.queue, self._index)
        elif state.status is PlaybackStatus.IDLE and self._queue:
            self.play_at(max(0, self._index))

    def pause(self) -> None:
        engine = self._engine
        if engine is None or not self.state.is_active:
            return
        engine.pause()
        self._set_status(PlaybackStatus.PAUSED)

    def resume(self) -> None:
        engine = self._engine
        if engine is None:
            return
        engine.play()
        self._set_status(PlaybackStatus.PLAYING)

    def stop(self) -> None:
        with self._lock:
            self._generation += 1
            engine = self._engine
            self._state = self._state.evolve(
                status=PlaybackStatus.IDLE, track=None, position=0.0, duration=0.0, error=None
            )
        if engine is not None:
            try:
                engine.stop()
            except Exception:  # noqa: BLE001
                logger.exception("Could not stop the audio engine")
        self._publish_state()

    def next(self) -> None:
        with self._lock:
            target = self._index + 1
            has_next = target < len(self._queue)
        if has_next:
            self.play_at(target)
        elif self.state.is_active:
            self.stop()

    def previous(self) -> None:
        state = self.state
        if state.position > 5.0 and state.track is not None:
            self.seek_absolute(0.0)
            return
        with self._lock:
            target = self._index - 1
            has_previous = target >= 0
        if has_previous:
            self.play_at(target)

    def seek_relative(self, delta: float) -> None:
        state = self.state
        self.seek_absolute(state.position + delta)

    def seek_absolute(self, position: float) -> None:
        engine = self._engine
        state = self.state
        if engine is None or not state.is_active:
            return
        limit = state.duration or 0.0
        clamped = max(0.0, position if limit <= 0 else min(position, max(0.0, limit - 0.5)))
        engine.seek(clamped)
        with self._lock:
            self._state = self._state.evolve(position=clamped)
        self._bus.publish("player.position", position=clamped, duration=state.duration)

    def set_volume(self, volume: int) -> None:
        volume = max(0, min(100, int(volume)))
        with self._lock:
            self._state = self._state.evolve(volume=volume, muted=False)
            engine = self._engine
        if engine is not None:
            try:
                engine.set_volume(volume)
            except Exception:  # noqa: BLE001
                logger.exception("Could not change the volume")
        self._publish_state()

    def toggle_mute(self) -> None:
        muted = not self.state.muted
        with self._lock:
            self._state = self._state.evolve(muted=muted)
            engine = self._engine
        if engine is not None:
            try:
                engine.set_mute(muted)
            except Exception:  # noqa: BLE001
                logger.exception("Could not mute")
        self._publish_state()

    def apply_settings(
        self,
        volume: int | None = None,
        seek_seconds: int | None = None,
        autoplay_next: bool | None = None,
    ) -> None:
        if volume is not None:
            self.set_volume(volume)
        if seek_seconds is not None:
            self.seek_seconds = max(1, int(seek_seconds))
        if autoplay_next is not None:
            self.autoplay_next = autoplay_next

    def shutdown(self) -> None:
        with self._lock:
            engine = self._engine
            self._engine = None
            self._generation += 1
        if engine is not None:
            try:
                engine.close()
            except Exception:  # noqa: BLE001
                logger.exception("Could not close the audio engine")

    # ---------------------------------------------------------------- workers
    def _start_track(self, track: Track, generation: int) -> None:
        try:
            stream = self._resolve(track)
            if generation != self._generation:
                return
            engine = self._ensure_engine()
            engine.load(stream.url, stream.headers)
            if self.state.status is PlaybackStatus.PAUSED:
                engine.pause()
            else:
                engine.play()
        except Exception as exc:  # noqa: BLE001 - DioraError or engine failure
            if generation != self._generation:
                return
            message = str(exc) or "La lecture a echoue."
            logger.error("Playback failed for %s: %s", track.id, message)
            with self._lock:
                self._state = self._state.evolve(status=PlaybackStatus.ERROR, error=message)
            self._publish_state()
            self._bus.publish("toast", message=message, kind="error")

    def _resolve(self, track: Track) -> ResolvedStream:
        key = f"stream::{track.source}::{track.id}"
        cached = self._cache.get(key, ttl=STREAM_CACHE_TTL)
        if isinstance(cached, dict) and float(cached.get("expires_at", 0)) > time.time():
            logger.debug("Stream cache hit for %s", track.id)
            return ResolvedStream(
                url=cached["url"],
                headers=cached.get("headers") or {},
                expires_at=cached.get("expires_at"),
            )
        stream = self._resolver.resolve(track)
        self._cache.set(
            key,
            {"url": stream.url, "headers": stream.headers, "expires_at": stream.expires_at},
        )
        return stream

    def _ensure_engine(self) -> AudioEngine:
        with self._engine_lock:
            if self._engine is None:
                engine = self._engine_factory(self._on_audio_event)
                engine.start()
                engine.set_volume(self.state.volume)
                self._engine = engine
            return self._engine

    # ----------------------------------------------------------------- events
    def _on_audio_event(self, name: str, payload: object) -> None:
        """Called from the mpv IPC thread. Never block here."""
        if name == "position" and isinstance(payload, (int, float)):
            with self._lock:
                self._state = self._state.evolve(position=float(payload))
                duration = self._state.duration
            self._bus.publish("player.position", position=float(payload), duration=duration)
        elif name == "duration" and isinstance(payload, (int, float)):
            with self._lock:
                self._state = self._state.evolve(duration=float(payload))
            self._publish_state()
        elif name == "paused" and isinstance(payload, bool):
            self._mpv_paused = payload
            if self.state.status in (PlaybackStatus.PLAYING, PlaybackStatus.PAUSED):
                self._set_status(PlaybackStatus.PAUSED if payload else PlaybackStatus.PLAYING)
        elif name == "loaded":
            self._on_loaded()
        elif name == "ended":
            self._on_ended()
        elif name == "error":
            message = str(payload) if payload else "La lecture a echoue."
            with self._lock:
                self._state = self._state.evolve(status=PlaybackStatus.ERROR, error=message)
            self._publish_state()
            self._bus.publish("toast", message=message, kind="error")
        elif name == "closed":
            logger.info("Audio engine closed")
        # "volume" and "muted" are driven by the UI, not by mpv, to avoid
        # feedback loops while the user drags a slider.

    def _on_loaded(self) -> None:
        with self._lock:
            status = PlaybackStatus.PAUSED if self._mpv_paused else PlaybackStatus.PLAYING
            track = self._state.track
            if track is None:
                return
            self._state = self._state.evolve(status=status, error=None)
            should_record = not self._recorded
            if should_record:
                self._recorded = True
        self._publish_state()
        if track is not None and should_record:
            self._history.add(track)

    def _on_ended(self) -> None:
        if self.autoplay_next:
            with self._lock:
                target = self._index + 1
                has_next = target < len(self._queue)
            if has_next:
                self.play_at(target)
                return
        self.stop()

    def _set_status(self, status: PlaybackStatus) -> None:
        with self._lock:
            if self._state.status == status:
                return
            self._state = self._state.evolve(status=status)
        self._publish_state()

    def _publish_state(self) -> None:
        self._bus.publish("player.state", state=self.state)


def _index_of(queue: list[Track], track: Track) -> int:
    for position, item in enumerate(queue):
        if item.id == track.id:
            return position
    return 0
