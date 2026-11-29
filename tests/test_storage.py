from __future__ import annotations

import json

from diora.adapters.storage.cache import TtlCache
from diora.adapters.storage.json_store import JsonStore


def test_write_then_read(tmp_path):
    store = JsonStore(tmp_path / "data.json")
    store.write({"a": 1})
    assert store.read() == {"a": 1}


def test_corrupted_file_returns_default_and_quarantines(tmp_path):
    path = tmp_path / "data.json"
    path.write_text("{not json", encoding="utf-8")
    store = JsonStore(path)
    assert store.read(default={"ok": True}) == {"ok": True}
    assert path.with_suffix(".json.broken").is_file()


def test_cache_hit_and_expiry(tmp_path):
    cache = TtlCache(JsonStore(tmp_path / "cache.json"))
    cache.set("key", {"value": 1})
    assert cache.get("key") == {"value": 1}
    assert cache.get("key", ttl=0) is None
    assert cache.get("missing") is None


def test_cache_survives_reload(tmp_path):
    path = tmp_path / "cache.json"
    TtlCache(JsonStore(path)).set("persisted", [1, 2, 3])
    again = TtlCache(JsonStore(path))
    assert again.get("persisted") == [1, 2, 3]


def test_cache_prunes_expired_entries(tmp_path):
    path = tmp_path / "cache.json"
    path.write_text(
        json.dumps({"version": 1, "entries": {"old": {"at": 0, "value": "x"}}}),
        encoding="utf-8",
    )
    cache = TtlCache(JsonStore(path))
    assert cache.get("old") is None
