"""mpv-backed audio engine.

mpv runs as a headless child process: ``--no-video`` means it decodes only the
audio stream, which keeps CPU and RAM very low and is what makes "background
playback" work. We talk to it over its JSON IPC pipe (see ``mpv_ipc``), so no
DLL, no ctypes binding, and a crash of mpv cannot take the UI down.

Events are pushed through ``on_event(name, payload)`` with these names:
``loaded``, ``start``, ``position``, ``duration``, ``paused``, ``volume``,
``muted``, ``ended``, ``error``, ``closed``.
"""

from __future__ import annotations

import logging
import os
import subprocess
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from diora.adapters.audio.mpv_ipc import MpvIpc
from diora.core.errors import AudioEngineError

logger = logging.getLogger(__name__)

POSITION_THROTTLE = 0.25  # seconds between position events sent to the service

# property name -> id used with observe_property
OBSERVED = {
    "time-pos": 1,
    "duration": 2,
    "pause": 3,
    "volume": 4,
    "mute": 5,
    "idle-active": 6,
}

EventHandler = Callable[[str, Any], None]


class MpvAudioEngine:
    def __init__(
        self,
        exe: Path,
        volume: int = 70,
        on_event: EventHandler | None = None,
        log_file: Path | None = None,
    ) -> None:
        self._exe = Path(exe)
        self._volume = max(0, min(100, int(volume)))
        self._on_event = on_event or (lambda name, payload: None)
        self._log_file = log_file
        self._process: subprocess.Popen[bytes] | None = None
        self._ipc: MpvIpc | None = None
        self._position = 0.0
        self._last_position_sent = 0.0

    # ------------------------------------------------------------- lifecycle
    def start(self, timeout: float = 15.0) -> None:
        if self._ipc is not None:
            return
        if not self._exe.is_file():
            raise AudioEngineError(
                f"mpv est introuvable : {self._exe}\n"
                "Lancez scripts/fetch_mpv.py (ou dev.bat) pour le télécharger."
            )

        pipe = rf"\\.\pipe\diora-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        args = [
            str(self._exe),
            "--no-config",
            "--idle=yes",
            "--no-video",
            "--no-terminal",
            "--force-window=no",
            "--audio-display=no",
            "--audio-client-name=Diora",
            f"--volume={self._volume}",
            f"--input-ipc-server={pipe}",
            "--cache=yes",
            "--cache-pause=no",
            "--demuxer-max-bytes=64MiB",
            "--demuxer-readahead-secs=30",
            "--gapless-audio=yes",
            "--ytdl=no",
            "--msg-level=all=warn",
        ]

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        stderr_target: Any = subprocess.DEVNULL
        if self._log_file is not None:
            self._log_file.parent.mkdir(parents=True, exist_ok=True)
            stderr_target = open(self._log_file, "ab")  # noqa: SIM115 - lives as long as mpv

        try:
            self._process = subprocess.Popen(  # noqa: S603 - fixed, validated binary
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=stderr_target,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise AudioEngineError(f"Impossible de démarrer mpv : {exc}") from exc

        ipc = MpvIpc(pipe)
        ipc.on_event = self._handle_event
        try:
            ipc.connect(timeout=timeout)
        except AudioEngineError:
            self._process.terminate()
            self._process = None
            raise
        self._ipc = ipc

        for name, prop_id in OBSERVED.items():
            # Reply is irrelevant: observe_property only fails on a bad name,
            # which would be a programming error we catch in tests.
            ipc.command("observe_property", prop_id, name)
        logger.info("mpv started (pid %s)", self._process.pid)

    def close(self) -> None:
        ipc, process = self._ipc, self._process
        self._ipc = None
        self._process = None

        if ipc is not None and process is not None and process.poll() is None:
            # Async on purpose: mpv usually exits before answering "quit", so a
            # synchronous call would always wait for its timeout.
            try:
                ipc.command("quit")
            except (AudioEngineError, OSError):
                logger.debug("mpv did not accept quit", exc_info=True)

        if process is not None:
            try:
                process.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                logger.warning("mpv did not exit in time, terminating it")
                process.terminate()
                try:
                    process.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    process.kill()

        # The pipe must be closed once the process is gone, otherwise the reader
        # thread can stay blocked in a Windows named-pipe read.
        if ipc is not None:
            ipc.close()
        logger.info("mpv stopped")

    # --------------------------------------------------------------- controls
    def load(self, url: str, headers: dict[str, str] | None = None) -> None:
        ipc = self._require_ipc()
        if headers:
            fields = [f"{key}: {value}" for key, value in headers.items()]
            ipc.command("set_property", "http-header-fields", fields)
        else:
            ipc.command("set_property", "http-header-fields", [])
        self._position = 0.0
        ipc.command("loadfile", url, "replace")

    def play(self) -> None:
        self._require_ipc().command("set_property", "pause", False)

    def pause(self) -> None:
        self._require_ipc().command("set_property", "pause", True)

    def stop(self) -> None:
        self._position = 0.0
        self._require_ipc().command("stop")

    def seek(self, position: float) -> None:
        self._require_ipc().command("seek", max(0.0, float(position)), "absolute")

    def set_volume(self, volume: int) -> None:
        self._volume = max(0, min(100, int(volume)))
        self._require_ipc().command("set_property", "volume", self._volume)

    def set_mute(self, muted: bool) -> None:
        self._require_ipc().command("set_property", "mute", bool(muted))

    @property
    def position(self) -> float:
        return self._position

    # ---------------------------------------------------------------- events
    def _require_ipc(self) -> MpvIpc:
        if self._ipc is None:
            raise AudioEngineError("Le lecteur audio n'est pas démarré")
        return self._ipc

    def _emit(self, name: str, payload: Any = None) -> None:
        try:
            self._on_event(name, payload)
        except Exception:  # noqa: BLE001
            logger.exception("Audio event handler failed (%s)", name)

    def _handle_event(self, message: dict[str, Any]) -> None:
        # Never send a synchronous command from here: this runs on the IPC
        # reader thread and would deadlock waiting for its own reply.
        event = message.get("event")
        if event == "property-change":
            name = message.get("name")
            data = message.get("data")
            if name == "time-pos" and isinstance(data, (int, float)):
                self._position = float(data)
                now = time.monotonic()
                if now - self._last_position_sent >= POSITION_THROTTLE:
                    self._last_position_sent = now
                    self._emit("position", self._position)
            elif name == "duration" and isinstance(data, (int, float)):
                self._emit("duration", float(data))
            elif name == "pause" and data is not None:
                self._emit("paused", bool(data))
            elif name == "volume" and isinstance(data, (int, float)):
                self._emit("volume", int(round(data)))
            elif name == "mute" and data is not None:
                self._emit("muted", bool(data))
        elif event == "file-loaded":
            self._emit("loaded")
        elif event == "start-file":
            self._emit("start")
        elif event == "end-file":
            reason = message.get("reason")
            if reason == "eof":
                self._emit("ended")
            elif reason == "error":
                detail = message.get("file_error") or "erreur de lecture"
                self._emit("error", f"YouTube n'a pas pu fournir ce flux ({detail})")
        elif event == "shutdown":
            self._emit("closed")
