"""Customisable keyboard shortcuts.

Combos are stored as readable strings ("Control+1", "space", "Control+Right")
and translated to Tk bindings here. The default tab shortcuts are the Chrome
ones (Ctrl+1..4), as requested.
"""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable

logger = logging.getLogger(__name__)

MODIFIER_ALIASES = {
    "ctrl": "Control",
    "control": "Control",
    "alt": "Alt",
    "opt": "Alt",
    "shift": "Shift",
    "super": "Super",
    "win": "Super",
    "cmd": "Command",
}

# canonical lowercase name -> Tk keysym
KEY_NAMES = {
    "space": "space",
    "esc": "Escape",
    "escape": "Escape",
    "enter": "Return",
    "return": "Return",
    "tab": "Tab",
    "backspace": "BackSpace",
    "delete": "Delete",
    "del": "Delete",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "pageup": "Prior",
    "pagedown": "Next",
    "left": "Left",
    "right": "Right",
    "up": "Up",
    "down": "Down",
    "plus": "plus",
    "minus": "minus",
    "period": "period",
    "comma": "comma",
    "slash": "slash",
    "semicolon": "semicolon",
    "apostrophe": "apostrophe",
    "bracketleft": "bracketleft",
    "bracketright": "bracketright",
}

TEXT_WIDGET_CLASSES = {"Entry", "Text", "TCombobox", "Spinbox"}


def parse(combo: str) -> tuple[list[str], str]:
    """``"ctrl+shift+k"`` -> ``(["Control", "Shift"], "k")``."""
    parts = [part for part in str(combo).replace(" ", "").split("+") if part]
    if not parts:
        return [], ""
    key = parts[-1]
    modifiers: list[str] = []
    for part in parts[:-1]:
        canonical = MODIFIER_ALIASES.get(part.lower())
        if canonical and canonical not in modifiers:
            modifiers.append(canonical)

    lowered = key.lower()
    if lowered in KEY_NAMES:
        return modifiers, KEY_NAMES[lowered]
    if len(key) == 1 and key.isalnum():
        return modifiers, lowered
    if lowered.startswith("f") and lowered[1:].isdigit():
        return modifiers, f"F{int(lowered[1:])}"
    return modifiers, key[:1].upper() + key[1:]


def normalize(combo: str) -> str:
    modifiers, key = parse(combo)
    if not key:
        return ""
    return "+".join([*modifiers, key])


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
    """Installs the user's shortcuts on the root window."""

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
            self._root.bind_all(sequence, self._wrap(action, handler), add="+")
            self._bound.append((sequence, action))

    def uninstall(self) -> None:
        for sequence, action in self._bound:
            try:
                self._root.unbind_all(sequence)
            except tk.TclError:
                logger.debug("Could not unbind %s (%s)", sequence, action)
        self._bound.clear()

    def _wrap(self, action: str, handler: Callable[[], None]) -> Callable[[tk.Event], str | None]:
        def callback(event: tk.Event) -> str | None:
            if is_text_input(event.widget):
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
