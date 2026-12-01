r"""Client for mpv's JSON IPC.

mpv exposes a line-delimited JSON protocol on a named pipe
(``--input-ipc-server=\\.\pipe\\name`` on Windows). This module owns the socket
file, a reader thread and request/response correlation. It knows nothing about
tracks or the UI.

Protocol: https://mpv.io/manual/master/#json-ipc
"""

from __future__ import annotations

import ctypes
import itertools
import json
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

from diora.core.errors import AudioEngineError

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT = 10.0


def _pipe_handle(file_object: Any) -> int | None:
    """OS handle of an open file, used for non-blocking readiness checks."""
    try:
        import msvcrt

        return int(msvcrt.get_osfhandle(file_object.fileno()))
    except (ImportError, OSError, ValueError):
        return None


def _bytes_available(handle: int) -> int:
    """Number of bytes ready on the pipe, or -1 if the pipe is gone.

    PeekNamedPipe is the only reliable non-blocking readiness check for a
    *synchronous* named-pipe handle: WaitForSingleObject is always signaled on
    such handles, which would lead straight back to a blocking read.
    """
    try:
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        available = wintypes.DWORD(0)
        ok = kernel32.PeekNamedPipe(
            ctypes.c_void_p(handle), None, 0, None, ctypes.byref(available), None
        )
        if not ok:
            return -1
        return int(available.value)
    except Exception:  # noqa: BLE001 - non-Windows
        return -2


class _PendingCommand:
    """One in-flight command waiting for mpv's reply."""

    def __init__(self) -> None:
        self.event = threading.Event()
        self.error: str | None = None
        self.data: Any = None


class MpvIpc:
    def __init__(self, pipe_path: str) -> None:
        self.pipe_path = pipe_path
        self.on_event: Callable[[dict[str, Any]], None] | None = None
        self._file: Any = None
        self._reader: threading.Thread | None = None
        self._pending: dict[int, _PendingCommand] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._buffer = b""
        self._closed = threading.Event()

    # ------------------------------------------------------------- lifecycle
    def connect(self, timeout: float = CONNECT_TIMEOUT) -> None:
        deadline = time.monotonic() + timeout
        last_error: OSError | None = None
        while time.monotonic() < deadline:
            try:
                self._file = open(self.pipe_path, "r+b", buffering=0)  # noqa: SIM115
                break
            except OSError as exc:  # mpv has not created the pipe yet
                last_error = exc
                time.sleep(0.05)
        if self._file is None:
            raise AudioEngineError(
                "Impossible de communiquer avec mpv (pipe introuvable). "
                "Vérifiez que bin/mpv.exe existe."
            ) from last_error
        self._closed.clear()
        self._reader = threading.Thread(target=self._read_loop, name="mpv-ipc", daemon=True)
        self._reader.start()
        logger.debug("Connected to mpv IPC at %s", self.pipe_path)

    def close(self) -> None:
        """Close the pipe. Call it *after* mpv has exited.

        Closing the file while the reader thread is blocked in ``read`` can hang
        on Windows named pipes, so the engine stops the process first.
        """
        self._closed.set()
        for pending in list(self._pending.values()):
            pending.error = "mpv closed"
            pending.event.set()
        self._pending.clear()

        if self._reader is not None:
            self._reader.join(timeout=1.0)
            self._reader = None
        try:
            if self._file is not None:
                self._file.close()
        except (OSError, ValueError):
            pass
        self._file = None

    # -------------------------------------------------------------- commands
    def command(self, *args: Any) -> _PendingCommand:
        """Send a command without waiting for its reply."""
        if self._file is None:
            raise AudioEngineError("mpv is not connected")
        request_id = next(self._ids)
        pending = _PendingCommand()
        with self._lock:
            self._pending[request_id] = pending
        payload = json.dumps({"command": list(args), "request_id": request_id}) + "\n"
        try:
            with self._write_lock:
                self._file.write(payload.encode("utf-8"))
        except (OSError, ValueError) as exc:
            with self._lock:
                self._pending.pop(request_id, None)
            raise AudioEngineError("mpv n'accepte plus de commandes") from exc
        return pending

    def command_sync(self, *args: Any, timeout: float = 5.0) -> Any:
        """Send a command and wait for mpv's reply."""
        pending = self.command(*args)
        if not pending.event.wait(timeout):
            raise AudioEngineError("mpv ne répond pas (délai dépassé)")
        if pending.error not in (None, "success"):
            raise AudioEngineError(f"mpv a refusé la commande : {pending.error}")
        return pending.data

    # ---------------------------------------------------------------- reader
    def _read_loop(self) -> None:
        assert self._file is not None
        handle = _pipe_handle(self._file)
        while not self._closed.is_set():
            if handle is not None:
                available = _bytes_available(handle)
                if available == 0:
                    time.sleep(0.01)
                    continue
                if available < 0:
                    break
            try:
                chunk = self._file.read(8192)
            except (OSError, ValueError):
                break
            if not chunk:
                break
            self._buffer += chunk
            while b"\n" in self._buffer:
                line, self._buffer = self._buffer.split(b"\n", 1)
                if line.strip():
                    self._dispatch(line)
        logger.debug("mpv IPC reader stopped")

    def _dispatch(self, line: bytes) -> None:
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            logger.debug("Ignoring non-JSON mpv line: %r", line[:200])
            return
        if not isinstance(message, dict):
            return

        request_id = message.get("request_id")
        if request_id is not None:
            with self._lock:
                pending = self._pending.pop(int(request_id), None)
            if pending is not None:
                pending.error = message.get("error", "success")
                pending.data = message.get("data")
                pending.event.set()
            return

        event = message.get("event")
        if event and self.on_event is not None:
            try:
                self.on_event(message)
            except Exception:  # noqa: BLE001 - never kill the reader thread
                logger.exception("mpv event handler failed for %s", event)
