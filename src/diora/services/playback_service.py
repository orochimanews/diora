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
from pathlib import Path

from diora.adapters.storage.cache import TtlCache
from diora.core.errors import AudioEngineError
from diora.core.events import EventBus
from diora.core.tasks import TaskRunner
from diora.domain.models import MediaMode, PlaybackState, PlaybackStatus, ResolvedStream, Track
from diora.domain.ports import AudioEngine, StreamResolver
from diora.services.history_service import HistoryService

logger = logging.getLogger(__name__)

STREAM_CACHE_TTL = 5 * 60 * 60
EventHandler = Callable[[str, object], None]
# The factory receives the window handle mpv should draw into, or None for a
# headless audio-only engine.
EngineFactory = Callable[[EventHandler, "int | None"], AudioEngine]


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
        self._mode = MediaMode.AUDIO
        self._surface: int | None = None
        self._recording_path: str | None = None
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

    @property
    def mode(self) -> MediaMode:
        return self._mode

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._recording_path is not None

    @property
    def recording_path(self) -> str | None:
        with self._lock:
            return self._recording_path

    # ------------------------------------------------------------------ mode
    def set_mode(self, mode: MediaMode) -> None:
        """Switch between audio and video, keeping the current track and time.

        mpv fixes its video output at start-up (``--wid`` or ``--no-video``), so
        the engine is recreated: the track is then reloaded at the same position
        in the new format. Nothing is resolved twice for the same mode thanks to
        the stream cache.
        """
        with self._lock:
            if self._mode is mode:
                return
            self._mode = mode
            self._state = self._state.evolve(mode=mode)
            state = self._state
        self._publish_state()
        self._drop_engine()
        if state.track is not None and state.is_active:
            self._reload()

    def attach_surface(self, handle: int | None) -> None:
        """Give the engine the widget (OS window handle) video must fill."""
        handle = int(handle) if handle else None
        with self._engine_lock:
            if handle == self._surface:
                return
            self._surface = handle
        # Only video uses the widget: an audio engine keeps playing through a UI
        # rebuild. In video mode the old panel is gone, so mpv must be recreated
        # and the track resumed in the new one.
        if self._mode is MediaMode.VIDEO and self._engine is not None:
            self._drop_engine()
            self._reload()

    def _reload(self) -> None:
        state = self.state
        if state.track is not None and state.is_active:
            self.play(
                state.track,
                self.queue,
                self._index,
                start_at=state.position,
                paused=state.status is PlaybackStatus.PAUSED,
            )

    # --------------------------------------------------------------- commands
    def play(
        self,
        track: Track,
        queue: Sequence[Track] | None = None,
        index: int | None = None,
        start_at: float = 0.0,
        paused: bool = False,
    ) -> None:
        # A new track must never append to the previous recording file.
        self.stop_recording()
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
                position=max(0.0, float(start_at)),
                duration=track.duration or 0.0,
                error=None,
                mode=self._mode,
            )
            self._recorded = False
        self._publish_state()
        self._runner.submit(
            self._start_track,
            track,
            generation,
            max(0.0, float(start_at)),
            paused,
            name=f"play:{track.id}",
        )

    def play_at(self, index: int) -> None:
        with self._lock:
            if not 0 <= index < len(self._queue):
                return
            track = self._queue[index]
        self.play(track, self.queue, index)

    def toggle(self) -> bool:
        """Play/pause, or restart the last track after an error.

        Returns ``False`` when there is nothing to resume or start, so callers
        (the global hotkey) can fall back to a default queue.
        """
        state = self.state
        if state.status is PlaybackStatus.PLAYING:
            self.pause()
            return True
        if state.status is PlaybackStatus.PAUSED:
            self.resume()
            return True
        if state.status is PlaybackStatus.ERROR and state.track is not None:
            self.play(state.track, self.queue, self._index)
            return True
        if state.status is PlaybackStatus.IDLE and self._queue:
            self.play_at(max(0, self._index))
            return True
        return False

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
        self.stop_recording()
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
        if not self._is_live() and state.position > 5.0 and state.track is not None:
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
        if engine is None or not state.is_active or self._is_live():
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

    # ------------------------------------------------------------- recording
    def start_recording(self, path: str | Path) -> None:
        """Ask mpv to save the stream it is already reading to ``path``."""
        with self._lock:
            engine = self._engine
            state = self._state
            already = self._recording_path is not None
        if already:
            return
        if engine is None or state.status not in (
            PlaybackStatus.PLAYING,
            PlaybackStatus.PAUSED,
        ):
            raise AudioEngineError("Lancez une radio avant d'enregistrer.")
        engine.start_recording(str(path))
        with self._lock:
            self._recording_path = str(path)
        self._bus.publish("player.recording", recording=True, path=str(path))

    def stop_recording(self) -> None:
        with self._lock:
            path = self._recording_path
            self._recording_path = None
            engine = self._engine
        if path is None:
            return
        if engine is not None:
            try:
                engine.stop_recording()
            except Exception:  # noqa: BLE001
                logger.exception("Could not stop the recording")
        self._bus.publish("player.recording", recording=False, path=path)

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
            self._generation += 1
        self._drop_engine()

    def _drop_engine(self) -> None:
        self.stop_recording()
        with self._engine_lock:
            engine = self._engine
            self._engine = None
        if engine is not None:
            try:
                engine.close()
            except Exception:  # noqa: BLE001
                logger.exception("Could not close the playback engine")

    # ---------------------------------------------------------------- workers
    def _start_track(
        self, track: Track, generation: int, start_at: float = 0.0, paused: bool = False
    ) -> None:
        try:
            stream = self._resolve(track)
            if generation != self._generation:
                return
            engine = self._ensure_engine()
            engine.load(stream.url, stream.headers, start=start_at, audio_url=stream.audio_url)
            if paused or self.state.status is PlaybackStatus.PAUSED:
                engine.pause()
            else:
                engine.play()
            if self._mode is MediaMode.VIDEO and stream.mode is MediaMode.AUDIO:
                self._bus.publish(
                    "toast",
                    message="Pas de vidéo pour ce titre : lecture audio seule.",
                    kind="info",
                )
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
        # One cache entry per mode: the same video has a different URL for the
        # audio-only and the progressive format.
        key = f"stream::{self._mode.value}::{track.source}::{track.id}"
        cached = self._cache.get(key, ttl=STREAM_CACHE_TTL)
        if isinstance(cached, dict) and float(cached.get("expires_at", 0)) > time.time():
            logger.debug("Stream cache hit for %s", track.id)
            return ResolvedStream(
                url=cached["url"],
                headers=cached.get("headers") or {},
                expires_at=cached.get("expires_at"),
                mode=MediaMode(cached.get("mode", MediaMode.AUDIO)),
                audio_url=cached.get("audio_url"),
            )
        stream = self._resolver.resolve(track, self._mode)
        self._cache.set(
            key,
            {
                "url": stream.url,
                "headers": stream.headers,
                "expires_at": stream.expires_at,
                "mode": stream.mode.value,
                "audio_url": stream.audio_url,
            },
        )
        return stream

    def _ensure_engine(self) -> AudioEngine:
        with self._engine_lock:
            if self._engine is None:
                surface = self._surface if self._mode is MediaMode.VIDEO else None
                engine = self._engine_factory(self._on_audio_event, surface)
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
            self.stop_recording()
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

    def _is_live(self) -> bool:
        """Radio streams have no timeline: seeking and the restart shortcut are no-ops."""
        track = self.state.track
        return track is not None and track.source == "radio"


def _index_of(queue: list[Track], track: Track) -> int:
    for position, item in enumerate(queue):
        if item.id == track.id:
            return position
    return 0
