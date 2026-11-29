"""A tiny TTL cache persisted as JSON.

Searching YouTube costs one to three seconds, so identical queries are cached
for a few hours. Stream URLs expire much faster and use a shorter TTL.
"""

from __future__ import annotations

import time
from typing import Any

from diora.adapters.storage.json_store import JsonStore

DEFAULT_TTL = 6 * 60 * 60  # searches
MAX_ENTRIES = 200


class TtlCache:
    def __init__(self, store: JsonStore, default_ttl: float = DEFAULT_TTL) -> None:
        self._store = store
        self._default_ttl = default_ttl
        self._entries: dict[str, dict[str, Any]] = {}
        raw = store.read(default={}) or {}
        if isinstance(raw, dict):
            entries = raw.get("entries", {})
            if isinstance(entries, dict):
                self._entries = {
                    key: value
                    for key, value in entries.items()
                    if isinstance(value, dict) and "at" in value
                }
        self.prune()

    def get(self, key: str, ttl: float | None = None) -> Any | None:
        entry = self._entries.get(key)
        if not entry:
            return None
        max_age = self._default_ttl if ttl is None else ttl
        if time.time() - float(entry.get("at", 0)) > max_age:
            return None
        return entry.get("value")

    def set(self, key: str, value: Any) -> None:
        self._entries[key] = {"at": time.time(), "value": value}
        if len(self._entries) > MAX_ENTRIES:
            self.prune(force=True)
        self._flush()

    def delete(self, key: str) -> None:
        if self._entries.pop(key, None) is not None:
            self._flush()

    def prune(self, force: bool = False) -> None:
        now = time.time()
        expired = [
            key
            for key, entry in self._entries.items()
            if now - float(entry.get("at", 0)) > self._default_ttl
        ]
        for key in expired:
            self._entries.pop(key, None)
        if force or expired:
            # Keep the most recent entries when the cache is full.
            if len(self._entries) > MAX_ENTRIES:
                ordered = sorted(self._entries.items(), key=lambda item: item[1]["at"], reverse=True)
                self._entries = dict(ordered[:MAX_ENTRIES])
            self._flush()

    def clear(self) -> None:
        self._entries.clear()
        self._flush()

    def _flush(self) -> None:
        try:
            self._store.write({"version": 1, "entries": self._entries})
        except OSError:
            pass
