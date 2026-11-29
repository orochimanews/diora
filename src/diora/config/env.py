"""Minimal ``.env`` reader.

No third-party dependency: the format we need is ``KEY=VALUE`` with optional
quotes and comments. Real environment variables always win, so a shell value
can override the file without editing it.
"""

from __future__ import annotations

import os
from pathlib import Path

_loaded: dict[str, str] = {}


def parse_dotenv(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def load_dotenv(path: Path) -> dict[str, str]:
    """Load ``path`` into ``os.environ`` without overriding existing variables."""
    global _loaded
    if not path.is_file():
        return {}
    try:
        values = parse_dotenv(path.read_text(encoding="utf-8-sig"))
    except OSError:
        return {}
    _loaded = values
    for key, value in values.items():
        os.environ.setdefault(key, value)
    return values


def reload_dotenv(path: Path) -> dict[str, str]:
    """Re-read the file and refresh values that previously came from it."""
    for key in _loaded:
        os.environ.pop(key, None)
    return load_dotenv(path)


def env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def env_bool(key: str, default: bool = False) -> bool:
    raw = env(key, "").lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")
