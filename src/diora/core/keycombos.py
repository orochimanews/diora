"""Keyboard combo grammar shared by the UI and the global-hotkey adapter.

A combo is a readable string such as ``"Control+Shift+Tab"`` or ``"Alt+p"``.
The canonical key names are the ones used in ``data/settings.toml``; the Tk
translation stays in ``ui/shortcuts.py``, the Win32 translation in
``adapters/windows/global_hotkey.py``.
"""

from __future__ import annotations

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

# canonical lowercase name -> canonical key name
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
