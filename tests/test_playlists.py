from __future__ import annotations

from diora.adapters.storage.json_store import JsonStore
from diora.adapters.storage.playlist_store import MAX_NAME_LENGTH, PlaylistStore
from diora.core.events import EventBus
from diora.domain.models import Track
from diora.services.playlist_service import PlaylistService
from tests.conftest import Recorder


def make_track(index: int) -> Track:
    return Track(id=f"id{index}", title=f"Track {index}", channel="Chan", duration=200.0)


def make_store(tmp_path) -> PlaylistStore:
    return PlaylistStore(JsonStore(tmp_path / "playlists.json"))


def test_create_rename_delete_round_trip(tmp_path):
    store = make_store(tmp_path)
    playlist = store.create("  Favoris  ")
    assert playlist.name == "Favoris"
    assert store.get(playlist.id).name == "Favoris"

    assert store.rename(playlist.id, "Le soir")
    reloaded = make_store(tmp_path).get(playlist.id)
    assert reloaded is not None
    assert reloaded.name == "Le soir"

    assert store.delete(playlist.id)
    assert make_store(tmp_path).all() == []


def test_add_track_is_deduplicated_and_removable(tmp_path):
    store = make_store(tmp_path)
    playlist = store.create("Mix")
    first = make_track(1)

    assert store.add_track(playlist.id, first)
    assert not store.add_track(playlist.id, first)
    assert [track.id for track in store.get(playlist.id).tracks] == ["id1"]

    assert store.remove_track(playlist.id, first.id)
    assert store.get(playlist.id).tracks == ()


def test_move_track_changes_the_order(tmp_path):
    store = make_store(tmp_path)
    playlist = store.create("Mix")
    for index in range(3):
        store.add_track(playlist.id, make_track(index))

    assert store.move_track(playlist.id, 2, -1) == 1
    assert [track.id for track in store.get(playlist.id).tracks] == ["id0", "id2", "id1"]
    assert store.move_track(playlist.id, 0, -1) is None
    assert store.move_track(playlist.id, 5, 1) is None


def test_move_playlist_changes_the_order(tmp_path):
    store = make_store(tmp_path)
    first = store.create("Un")
    second = store.create("Deux")
    third = store.create("Trois")

    assert store.move_playlist(third.id, -1) == 1
    assert [playlist.id for playlist in store.all()] == [first.id, third.id, second.id]
    assert store.move_playlist(first.id, -1) is None
    assert store.move_playlist(third.id, 2) is None
    assert store.move_playlist("missing", 1) is None
    # The new order is persisted.
    assert [playlist.id for playlist in make_store(tmp_path).all()] == [
        first.id,
        third.id,
        second.id,
    ]


def test_names_are_cleaned_and_missing_ids_are_ignored(tmp_path):
    store = make_store(tmp_path)
    playlist = store.create("   ")
    assert playlist.name == "Sans titre"
    assert not store.rename("missing", "Nouveau")
    assert store.rename(playlist.id, "x" * (MAX_NAME_LENGTH + 20))
    assert len(store.get(playlist.id).name) == MAX_NAME_LENGTH


def test_corrupted_entries_are_skipped(tmp_path):
    path = tmp_path / "playlists.json"
    path.write_text(
        '{"playlists": [{"id": "ok", "name": "Bien", "tracks": [{"id": "v1", "title": "T"}]},'
        ' {"name": "sans id"}, "bad"]}',
        encoding="utf-8",
    )
    store = PlaylistStore(JsonStore(path))
    assert [playlist.id for playlist in store.all()] == ["ok"]
    assert [track.id for track in store.get("ok").tracks] == ["v1"]


def test_first_playable_skips_empty_playlists(tmp_path):
    store = make_store(tmp_path)
    service = PlaylistService(store, EventBus())
    assert service.first_playable() is None

    store.create("Vide")
    filled = store.create("Remplie")
    store.add_track(filled.id, make_track(1))

    assert service.first_playable() is not None
    assert service.first_playable().id == filled.id


def test_service_publishes_changes_and_toasts(tmp_path, bus):
    service = PlaylistService(make_store(tmp_path), bus)
    changed = Recorder(bus, "playlists.changed")
    toasts = Recorder(bus, "toast")
    track = make_track(1)

    playlist = service.create("Mix")
    assert changed.events
    assert toasts.last()["kind"] == "success"

    assert service.add_track(playlist.id, track)
    assert [item.id for item in service.tracks(playlist.id)] == ["id1"]
    assert not service.add_track(playlist.id, track)
    assert toasts.last()["kind"] == "info"

    assert service.move_track(playlist.id, 0, 1) is None
    assert service.rename(playlist.id, "Autre")
    assert service.delete(playlist.id)
    assert service.all() == []
