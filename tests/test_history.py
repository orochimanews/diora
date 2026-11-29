from __future__ import annotations

from diora.adapters.storage.history_store import MAX_ENTRIES, HistoryStore
from diora.adapters.storage.json_store import JsonStore
from diora.domain.models import Track


def make_track(index: int) -> Track:
    return Track(id=f"id{index}", title=f"Track {index}", channel="Chan", duration=200.0)


def test_add_and_read(tmp_path):
    history = HistoryStore(JsonStore(tmp_path / "history.json"))
    history.add(make_track(1), played_at=1000.0)
    entries = history.recent()
    assert len(entries) == 1
    played_at, track = entries[0]
    assert played_at == 1000.0
    assert track.id == "id1"


def test_most_recent_first_and_deduplicated(tmp_path):
    history = HistoryStore(JsonStore(tmp_path / "history.json"))
    history.add(make_track(1), played_at=1000.0)
    history.add(make_track(2), played_at=2000.0)
    history.add(make_track(1), played_at=3000.0)
    entries = history.recent()
    assert [track.id for _at, track in entries] == ["id1", "id2"]
    assert entries[0][0] == 3000.0


def test_cap_and_clear(tmp_path):
    history = HistoryStore(JsonStore(tmp_path / "history.json"))
    for index in range(MAX_ENTRIES + 20):
        history.add(make_track(index), played_at=float(index))
    assert len(history.recent(limit=MAX_ENTRIES + 50)) == MAX_ENTRIES
    history.clear()
    assert history.recent() == []


def test_corrupted_entries_are_skipped(tmp_path):
    path = tmp_path / "history.json"
    path.write_text('{"items": [{"played_at": 1, "track": {"id": "ok", "title": "T"}}, {"bad": 1}]}', encoding="utf-8")
    history = HistoryStore(JsonStore(path))
    assert [track.id for _at, track in history.recent()] == ["ok"]
