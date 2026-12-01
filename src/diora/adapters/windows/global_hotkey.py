"""System-wide keyboard shortcut on Windows (``RegisterHotKey``).

Windows delivers ``WM_HOTKEY`` to the *thread* that registered the hotkey, so a
dedicated thread registers the combo and pumps its own message queue. It never
touches Tk: the callback (called from that thread) publishes on the event bus,
and ``UiBridge`` replays it on the main thread.
"""

from __future__ import annotations

import ctypes
import logging
import threading
from collections.abc import Callable

from diora.core.keycombos import parse

logger = logging.getLogger(__name__)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
# Holding the combo must not toggle play/pause ten times per second.
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
PM_NOREMOVE = 0x0000
PM_REMOVE = 0x0001

HOTKEY_ID = 0x4449  # "DI"
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

MODIFIER_FLAGS = {
    "Control": MOD_CONTROL,
    "Alt": MOD_ALT,
    "Shift": MOD_SHIFT,
    "Super": MOD_WIN,
}

# Canonical key names (see core/keycombos.py) -> Windows virtual-key codes.
VK_KEYS = {
    "space": 0x20,
    "Prior": 0x21,
    "Next": 0x22,
    "End": 0x23,
    "Home": 0x24,
    "Left": 0x25,
    "Up": 0x26,
    "Right": 0x27,
    "Down": 0x28,
    "Insert": 0x2D,
    "Delete": 0x2E,
    "BackSpace": 0x08,
    "Tab": 0x09,
    "Return": 0x0D,
    "Escape": 0x1B,
    "plus": 0xBB,
    "minus": 0xBD,
    "period": 0xBE,
    "comma": 0xBC,
    "slash": 0xBF,
    "semicolon": 0xBA,
    "apostrophe": 0xDE,
    "bracketleft": 0xDB,
    "bracketright": 0xDD,
}


def to_native(combo: str) -> tuple[int, int]:
    """Translate a combo into ``(MOD_* flags, virtual-key code)``.

    Raises ``ValueError`` with a French, user-facing message when the combo
    cannot be registered (no modifier, unknown key, ...).
    """
    modifiers, key = parse(combo)
    if not key:
        raise ValueError("Choisissez une combinaison pour le raccourci global.")
    if not modifiers:
        raise ValueError("Le raccourci global doit inclure Ctrl, Alt, Maj ou Win.")
    flags = MOD_NOREPEAT
    for modifier in modifiers:
        flag = MODIFIER_FLAGS.get(modifier)
        if flag is None:
            raise ValueError(f"Modificateur non pris en charge : {modifier}.")
        flags |= flag
    virtual_key = _virtual_key(key)
    if virtual_key is None:
        raise ValueError(f"Touche non prise en charge pour un raccourci global : {key}.")
    return flags, virtual_key


def _virtual_key(key: str) -> int | None:
    if len(key) == 1 and key.isalnum():
        return ord(key.upper())
    if key in VK_KEYS:
        return VK_KEYS[key]
    if key.startswith("F") and key[1:].isdigit():
        number = int(key[1:])
        if 1 <= number <= 24:
            return 0x70 + number - 1  # VK_F1..VK_F24
    return None


class WindowsGlobalHotkey:
    """Registers one global hotkey; ``error`` tells why it failed, if it did."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._error: str | None = None
        self._on_press: Callable[[], None] | None = None

    @property
    def error(self) -> str | None:
        return self._error

    def start(self, combo: str, on_press: Callable[[], None]) -> None:
        self.stop()
        self._on_press = on_press
        self._error = None
        if not hasattr(ctypes, "windll"):
            self._error = "Les raccourcis globaux fonctionnent uniquement sous Windows."
            return
        self._stop.clear()
        self._ready.clear()
        self._thread = threading.Thread(
            target=self._run, args=(combo,), name="diora-hotkey", daemon=True
        )
        self._thread.start()
        # The thread registers before signalling: callers know the outcome
        # immediately and can show a message instead of failing silently.
        if not self._ready.wait(2.0):
            self._error = "Impossible d'activer le raccourci global."
            self.stop()

    def stop(self) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)

    # -------------------------------------------------------------- internals
    def _run(self, combo: str) -> None:
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.RegisterHotKey.argtypes = [
            wintypes.HWND,
            ctypes.c_int,
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.PeekMessageW.restype = wintypes.BOOL

        try:
            modifiers, virtual_key = to_native(combo)
        except ValueError as exc:
            self._error = str(exc)
            self._ready.set()
            return

        message = wintypes.MSG()
        # Create the thread's message queue before registering, so WM_HOTKEY
        # is posted to a queue that exists.
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_NOREMOVE)
        if not user32.RegisterHotKey(None, HOTKEY_ID, modifiers, virtual_key):
            error_code = ctypes.get_last_error()
            logger.warning("Global hotkey %s not registered (error %s)", combo, error_code)
            self._error = _registration_error(combo, error_code)
            self._ready.set()
            return

        logger.info("Global hotkey registered: %s", combo)
        self._ready.set()
        try:
            while not self._stop.is_set():
                while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_REMOVE):
                    if message.message == WM_HOTKEY and message.wParam == HOTKEY_ID:
                        self._dispatch()
                self._stop.wait(0.03)
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)

    def _dispatch(self) -> None:
        handler = self._on_press
        if handler is None:
            return
        try:
            handler()
        except Exception:  # noqa: BLE001 - a listener must survive its callback
            logger.exception("Global hotkey handler failed")


def _registration_error(combo: str, code: int) -> str:
    if code == ERROR_HOTKEY_ALREADY_REGISTERED:
        return f"Le raccourci global {combo} est déjà utilisé par un autre programme."
    return f"Le raccourci global {combo} n'a pas pu être enregistré."
