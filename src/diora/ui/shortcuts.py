"""Customisable keyboard shortcuts.

Combos are stored as readable strings ("Control+1", "space", "Control+Right")
and translated to Tk bindings here. The grammar itself lives in
``core/keycombos.py`` because the Win32 global-hotkey adapter parses the same
strings. The default tab shortcuts are the Chrome ones (Ctrl+1..7).
"""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable

from diora.core.keycombos import KEY_NAMES, normalize, parse

logger = logging.getLogger(__name__)

TEXT_WIDGET_CLASSES = {"Entry", "Text", "TCombobox", "Spinbox"}


DISPLAY_KEYS = {
    "space": "Espace",
    "period": ".",
    "comma": ",",
    "minus": "-",
    "plus": "+",
    "slash": "/",
    "Escape": "Échap",
    "Return": "Entrée",
    "BackSpace": "Retour",
    "Delete": "Suppr",
    "Insert": "Inser",
    "Prior": "Page↑",
    "Next": "Page↓",
    "Left": "←",
    "Right": "→",
    "Up": "↑",
    "Down": "↓",
    "Home": "Début",
    "End": "Fin",
    "Tab": "Tab",
}


def to_display(combo: str) -> str:
    modifiers, key = parse(combo)
    if not key:
        return ""
    short_mods = {"Control": "Ctrl", "Super": "Win"}
    display_key = DISPLAY_KEYS.get(key, key.upper() if len(key) == 1 and key.isalpha() else key)
    return "+".join([*(short_mods.get(m, m) for m in modifiers), display_key])


def to_tk(combo: str) -> str:
    modifiers, key = parse(combo)
    if not key:
        return ""
    if len(key) == 1 and key.isalnum():
        return "<" + "-".join([*modifiers, f"Key-{key.lower()}"]) + ">"
    return "<" + "-".join([*modifiers, key]) + ">"


def from_event(event: tk.Event) -> str | None:
    """Turn a key event into the same readable format, or None for modifiers."""
    key = event.keysym
    if key in ("Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Super_L", "Super_R"):
        return None

    modifiers: list[str] = []
    state = int(event.state)
    if state & 0x4:
        modifiers.append("Control")
    if state & 0x1:
        modifiers.append("Shift")
    # On Windows, Tk reports Alt through the 0x20000 mask.
    if state & 0x20000:
        modifiers.append("Alt")

    if len(key) == 1 and key.isalnum():
        normalized_key = key.lower()
    elif key.lower() in KEY_NAMES:
        normalized_key = KEY_NAMES[key.lower()]
    else:
        normalized_key = key
    return normalize("+".join([*modifiers, normalized_key]))


def is_text_input(widget: tk.Misc | None) -> bool:
    if widget is None:
        return False
    try:
        return widget.winfo_class() in TEXT_WIDGET_CLASSES
    except tk.TclError:
        return False


class ShortcutRegistry:
    """Installs the user's shortcuts on the root window.

    Bindings go on the root *widget* rather than ``bind_all``: every child of
    the main window carries the toplevel in its bindtags, so the shortcuts still
    fire everywhere, but they run before Tk's ``all`` tag. That matters for
    Ctrl+Tab, which Tk maps to ``<<NextWindow>>`` (focus traversal): a binding
    on ``all`` is silently skipped for it, a binding on the toplevel is not.
    """

    def __init__(self, root: tk.Misc, combos: dict[str, str], actions: dict[str, Callable[[], None]]) -> None:
        self._root = root
        self._combos = combos
        self._actions = actions
        self._bound: list[tuple[str, str]] = []

    def install(self) -> None:
        self.uninstall()
        seen: dict[str, str] = {}
        for action, combo in self._combos.items():
            handler = self._actions.get(action)
            sequence = to_tk(combo)
            if handler is None or not sequence:
                continue
            if sequence in seen:
                logger.warning(
                    "Shortcut conflict: %s and %s both use %s; keeping %s",
                    seen[sequence],
                    action,
                    combo,
                    action,
                )
                continue
            seen[sequence] = action
            self._root.bind(sequence, self._wrap(action, handler), add="+")
            self._bound.append((sequence, action))

    def uninstall(self) -> None:
        for sequence, action in self._bound:
            try:
                self._root.unbind(sequence)
            except tk.TclError:
                logger.debug("Could not unbind %s (%s)", sequence, action)
        self._bound.clear()

    def _wrap(self, action: str, handler: Callable[[], None]) -> Callable[[tk.Event], str | None]:
        # Typing must never trigger a shortcut, except the Tab-based tab
        # switches: they cannot type anything, and Chrome keeps them active
        # while the caret sits in a text field.
        is_tab_switch = parse(self._combos.get(action, ""))[1] == "Tab"

        def callback(event: tk.Event) -> str | None:
            if not is_tab_switch and is_text_input(event.widget):
                return None
            try:
                handler()
            except Exception:  # noqa: BLE001
                logger.exception("Shortcut %s (%s) failed", action, self._combos.get(action))
            return "break"

        return callback


def conflicts(combos: dict[str, str]) -> dict[str, list[str]]:
    seen: dict[str, list[str]] = {}
    for action, combo in combos.items():
        sequence = to_tk(combo)
        if sequence:
            seen.setdefault(sequence, []).append(action)
    return {sequence: actions for sequence, actions in seen.items() if len(actions) > 1}
