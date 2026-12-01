"""User preferences, stored in ``data/settings.toml``.

The file is generated with explanatory comments so it can be edited by hand.
Unknown keys are preserved on save: adding a key for a future version, or a
typo you want to keep for later, will not be silently destroyed.

Only settings that actually change something are listed here. Never add a
setting that is not wired to a behaviour.
"""

from __future__ import annotations

import json
import logging
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

HEADER = """\
# Diora settings
# Values are read at startup: restart Diora after editing this file by hand.
# The Settings dialog writes to this file too.
"""


@dataclass(frozen=True)
class Spec:
    section: str
    key: str
    default: Any
    comment: str = ""
    choices: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    kind: str = "str"  # str | int | float | bool


# (action name used in code) -> (default combo, comment shown in the file)
SHORTCUTS: dict[str, tuple[str, str]] = {
    "play_pause": ("space", "Play or pause the current track (Diora focused)"),
    "play_pause_global": (
        "Alt+p",
        "Play or pause even when Diora is in the background (Windows global shortcut)",
    ),
    "stop": ("Control+period", "Stop playback"),
    "next_track": ("Control+Right", "Next track in the queue"),
    "previous_track": ("Control+Left", "Previous track"),
    "seek_forward": ("Right", "Seek forward"),
    "seek_backward": ("Left", "Seek backward"),
    "volume_up": ("Control+Up", "Volume up"),
    "volume_down": ("Control+Down", "Volume down"),
    "mute": ("Control+M", "Mute or unmute"),
    "focus_search": ("Control+F", "Focus the search field"),
    "next_tab": ("Control+Tab", "Go to the next tab (same as Chrome)"),
    "previous_tab": ("Control+Shift+Tab", "Go to the previous tab (same as Chrome)"),
    "nav_playlists": ("Control+1", "Open the Playlists tab"),
    "nav_search": ("Control+2", "Open the Search tab (same as Chrome)"),
    "nav_radio": ("Control+3", "Open the Radio tab"),
    "nav_history": ("Control+4", "Open the History tab"),
    "nav_account": ("Control+5", "Open the Account tab"),
    "nav_local": ("Control+6", "Open the Local media tab"),
    "nav_settings": ("Control+7", "Open Settings"),
    "quit": ("Control+Q", "Quit Diora"),
}

# Old settings files numbered the tabs from Search (Ctrl+1). Playlists became
# the first tab, so the default combos shifted by one; only untouched defaults
# are moved, custom shortcuts are kept as they are.
LEGACY_TAB_SHORTCUTS: dict[str, tuple[str, str]] = {
    "nav_search": ("Control+1", "Control+2"),
    "nav_history": ("Control+2", "Control+3"),
    "nav_account": ("Control+3", "Control+4"),
    "nav_settings": ("Control+4", "Control+5"),
}

# The Radio tab was inserted just after Search. Only untouched defaults move;
# a combo chosen by the user keeps its value.
RADIO_TAB_SHORTCUTS: dict[str, tuple[str, str]] = {
    "nav_history": ("Control+3", "Control+4"),
    "nav_account": ("Control+4", "Control+5"),
    "nav_local": ("Control+5", "Control+6"),
    "nav_settings": ("Control+6", "Control+7"),
}

# Alt+P was briefly the in-app default. It is now the *global* shortcut, and
# Space is back for the in-app one. Only an untouched default moves.
LEGACY_PLAY_PAUSE = ("Alt+p", "space")

SPECS: tuple[Spec, ...] = (
    Spec("app", "theme", "dark", "dark | light", choices=("dark", "light")),
    Spec(
        "app",
        "ui_scale",
        1.0,
        "Font and widget scale, from 0.8 to 1.6",
        kind="float",
        minimum=0.8,
        maximum=1.6,
    ),
    Spec("app", "window_width", 1100, "Last window width in pixels", kind="int", minimum=780, maximum=3840),
    Spec("app", "window_height", 760, "Last window height in pixels", kind="int", minimum=520, maximum=2160),
    Spec("app", "window_x", -1, "Last window position (-1 = centred)", kind="int", minimum=-1, maximum=10000),
    Spec("app", "window_y", -1, "Last window position (-1 = centred)", kind="int", minimum=-1, maximum=10000),
    Spec(
        "app",
        "window_size",
        "last",
        "Window size on startup: last | maximized | large | medium | small",
        choices=("last", "maximized", "large", "medium", "small"),
    ),
    Spec(
        "app",
        "compact_nav",
        False,
        "Hide tab labels and keep icons only (automatic on narrow windows)",
        kind="bool",
    ),
    Spec(
        "app",
        "show_thumbnails",
        False,
        "Show video thumbnails in track lists (downloaded once, then cached)",
        kind="bool",
    ),
    Spec(
        "app",
        "show_related",
        False,
        "Show a related-videos panel on the right while a track plays",
        kind="bool",
    ),
    Spec("playback", "volume", 70, "Startup volume, 0-100", kind="int", minimum=0, maximum=100),
    Spec("playback", "remember_volume", True, "Save the volume when Diora closes", kind="bool"),
    Spec("playback", "seek_seconds", 5, "Seconds skipped by the seek shortcuts", kind="int", minimum=1, maximum=60),
    Spec("playback", "autoplay_next", True, "Play the next track when one ends", kind="bool"),
    Spec(
        "playback",
        "stream_quality",
        "best",
        "best | medium | low (audio bitrate ceiling)",
        choices=("best", "medium", "low"),
    ),
    Spec("youtube", "search_results", 25, "Number of results per search (10-50)", kind="int", minimum=10, maximum=50),
    Spec("youtube", "send_cookies_to_player", False, "Send account cookies when fetching the audio stream (may break playback)", kind="bool"),
) + tuple(
    Spec("shortcuts", action, default, comment)
    for action, (default, comment) in SHORTCUTS.items()
)


def _format_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_format_value(item) for item in value) + "]"
    # JSON strings are valid TOML basic strings and handle escaping for us.
    return json.dumps(str(value), ensure_ascii=False)


class Settings:
    """Validated settings with unknown keys preserved across saves."""

    def __init__(self, values: dict[str, dict[str, Any]] | None = None, unknown: dict[str, Any] | None = None):
        self._values: dict[str, dict[str, Any]] = {s.section: {} for s in SPECS}
        self._unknown: dict[str, Any] = unknown or {}
        for spec in SPECS:
            value = (values or {}).get(spec.section, {}).get(spec.key, spec.default)
            self._values[spec.section][spec.key] = self._coerce(spec, value)

    # ------------------------------------------------------------------ load
    @classmethod
    def load(cls, path: Path) -> Settings:
        if not path.is_file():
            settings = cls()
            settings.save(path)
            return settings
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            logger.error("Cannot read %s (%s). Using defaults.", path, exc)
            _backup(path)
            settings = cls()
            settings.save(path)
            return settings

        known_sections = {spec.section for spec in SPECS}
        known_keys = {(spec.section, spec.key) for spec in SPECS}
        unknown: dict[str, Any] = {}
        for section, content in raw.items():
            if section not in known_sections:
                unknown[section] = content
                continue
            if not isinstance(content, dict):
                logger.warning("Section [%s] must be a table, ignoring it", section)
                continue
            for key, value in content.items():
                if (section, key) not in known_keys:
                    unknown.setdefault(section, {})[key] = value
        _migrate_shortcuts(raw)
        return cls(values=raw, unknown=unknown)

    # ------------------------------------------------------------------ save
    def save(self, path: Path, extras: dict[str, Any] | None = None) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        lines: list[str] = [HEADER]
        for section in dict.fromkeys(spec.section for spec in SPECS):
            lines.append(f"[{section}]\n")
            for spec in SPECS:
                if spec.section != section:
                    continue
                if spec.comment:
                    lines.append(f"# {spec.comment}\n")
                lines.append(f"{spec.key} = {_format_value(self.get(section, spec.key))}\n")
            for key, value in self._unknown.get(section, {}).items():
                if isinstance(value, dict):
                    continue
                lines.append(f"{key} = {_format_value(value)}\n")
            lines.append("\n")

        for section, content in self._unknown.items():
            if section in {spec.section for spec in SPECS} or not isinstance(content, dict):
                continue
            lines.append(f"[{section}]\n")
            for key, value in content.items():
                lines.append(f"{key} = {_format_value(value)}\n")
            lines.append("\n")

        if extras:
            for section, content in extras.items():
                lines.append(f"[{section}]\n")
                for key, value in content.items():
                    lines.append(f"{key} = {_format_value(value)}\n")
                lines.append("\n")

        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text("".join(lines), encoding="utf-8", newline="\n")
        tmp.replace(path)

    # ----------------------------------------------------------------- access
    def get(self, section: str, key: str, default: Any = None) -> Any:
        return self._values.get(section, {}).get(key, default)

    def set(self, section: str, key: str, value: Any) -> None:
        spec = next((s for s in SPECS if s.section == section and s.key == key), None)
        if spec is None:
            logger.warning("Unknown setting %s.%s, ignoring write", section, key)
            return
        self._values.setdefault(section, {})[key] = self._coerce(spec, value)

    def shortcuts(self) -> dict[str, str]:
        return {action: self.get("shortcuts", action) for action in SHORTCUTS}

    def with_defaults(self) -> dict[str, dict[str, Any]]:
        return {s.section: {**self._values.get(s.section, {})} for s in SPECS}

    # ------------------------------------------------------------- validation
    @staticmethod
    def _coerce(spec: Spec, value: Any) -> Any:
        try:
            if spec.kind == "bool":
                if isinstance(value, bool):
                    return value
                raise ValueError("expected a boolean")
            if spec.kind == "int":
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError("expected a number")
                number = int(value)
                return _clamp(spec, number)
            if spec.kind == "float":
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError("expected a number")
                return round(_clamp(spec, float(value)), 2)
            text = str(value)
            if spec.choices and text not in spec.choices:
                raise ValueError(f"expected one of {spec.choices}")
            return text
        except (TypeError, ValueError) as exc:
            logger.warning(
                "Invalid value %r for %s.%s (%s), using default %r",
                value,
                spec.section,
                spec.key,
                exc,
                spec.default,
            )
            return spec.default


def _clamp(spec: Spec, number: float) -> float:
    if spec.minimum is not None:
        number = max(spec.minimum, number)
    if spec.maximum is not None:
        number = min(spec.maximum, number)
    return number


def _backup(path: Path) -> None:
    try:
        path.replace(path.with_suffix(path.suffix + ".broken"))
    except OSError:
        pass


def _migrate_shortcuts(raw: dict[str, Any]) -> None:
    shortcuts = raw.get("shortcuts")
    if not isinstance(shortcuts, dict):
        return
    if shortcuts.get("play_pause") == LEGACY_PLAY_PAUSE[0]:
        shortcuts["play_pause"] = LEGACY_PLAY_PAUSE[1]
    if "nav_playlists" not in shortcuts:
        for action, (old, new) in LEGACY_TAB_SHORTCUTS.items():
            if shortcuts.get(action) == old:
                shortcuts[action] = new
    # The Local tab was inserted before Settings: the old default Ctrl+5 must
    # become Ctrl+6, but a combo the user chose himself is left alone.
    if "nav_local" not in shortcuts and shortcuts.get("nav_settings") == "Control+5":
        shortcuts["nav_settings"] = "Control+6"
    if "nav_radio" not in shortcuts:
        for action, (old, new) in RADIO_TAB_SHORTCUTS.items():
            if shortcuts.get(action) == old:
                shortcuts[action] = new
