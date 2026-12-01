from __future__ import annotations

from types import SimpleNamespace

from diora.adapters.storage.cache import TtlCache
from diora.adapters.storage.json_store import JsonStore
from diora.domain.models import AccountInfo, Playlist, Track
from diora.services.feed_service import FeedService
from tests.conftest import Recorder


class FakeFeed:
    def __init__(self) -> None:
        self.home_calls = 0
        self.playlists_calls = 0
        self.playlist_calls: list[tuple[str, int]] = []
        self.related_calls: list[tuple[str, int]] = []
        self.fail = False

    def home(self, limit: int) -> list[Track]:
        self.home_calls += 1
        if self.fail:
            raise RuntimeError("YouTube est injoignable.")
        return [Track(id=f"v{index:010d}", title=f"Vidéo {index}") for index in range(3)]

    def playlists(self, limit: int) -> list[Playlist]:
        self.playlists_calls += 1
        if self.fail:
            raise RuntimeError("YouTube est injoignable.")
        return [Playlist(id="PL1", title="Favoris", count=4)]

    def playlist_items(self, playlist_id: str, limit: int) -> list[Track]:
        self.playlist_calls.append((playlist_id, limit))
        if self.fail:
            raise RuntimeError("YouTube est injoignable.")
        return [Track(id="vid00000001", title="Premier")]

    def related(self, video_id: str, limit: int) -> list[Track]:
        self.related_calls.append((video_id, limit))
        if self.fail:
            raise RuntimeError("YouTube est injoignable.")
        return [Track(id=f"rel0000000{index}", title=f"Suggestion {index}") for index in range(3)]


def build(tmp_path, bus, runner, provider, status, limit=3):
    return FeedService(
        provider=provider,
        runner=runner,
        bus=bus,
        cache=TtlCache(JsonStore(tmp_path / "feed.json")),
        is_connected=lambda: status.connected,
        limit=limit,
    )


def test_home_publishes_tracks(tmp_path, bus, runner):
    provider = FakeFeed()
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=True))
    completed = Recorder(bus, "feed.home")

    service.home()

    assert provider.home_calls == 1
    assert len(completed.last()["tracks"]) == 3
    assert completed.last()["cached"] is False


def test_home_is_cached(tmp_path, bus, runner):
    provider = FakeFeed()
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=True))
    completed = Recorder(bus, "feed.home")

    service.home()
    service.home()

    assert provider.home_calls == 1
    assert completed.last()["cached"] is True


def test_home_force_bypasses_cache(tmp_path, bus, runner):
    provider = FakeFeed()
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=True))
    service.home()
    service.home(force=True)
    assert provider.home_calls == 2


def test_signed_out_service_does_nothing(tmp_path, bus, runner):
    provider = FakeFeed()
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=False))
    completed = Recorder(bus, "feed.home")

    service.home()

    assert provider.home_calls == 0
    assert completed.events == []


def test_playlists_and_playlist_items_are_published(tmp_path, bus, runner):
    provider = FakeFeed()
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=True))
    playlists = Recorder(bus, "feed.playlists")
    items = Recorder(bus, "feed.playlist")

    service.playlists()
    service.playlist("PL1", "Favoris")

    assert playlists.last()["playlists"][0].id == "PL1"
    assert provider.playlist_calls == [("PL1", 100)]
    assert items.last()["playlist_id"] == "PL1"
    assert items.last()["title"] == "Favoris"
    assert items.last()["tracks"][0].id == "vid00000001"


def test_related_works_signed_out_and_is_published(tmp_path, bus, runner):
    provider = FakeFeed()
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=False))
    completed = Recorder(bus, "feed.related")

    service.related("vid00000001")

    assert provider.related_calls == [("vid00000001", 20)]
    assert completed.last()["video_id"] == "vid00000001"
    assert len(completed.last()["tracks"]) == 3
    assert completed.last()["cached"] is False


def test_related_is_cached_per_video(tmp_path, bus, runner):
    provider = FakeFeed()
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=False))
    completed = Recorder(bus, "feed.related")

    service.related("vid00000001")
    service.related("vid00000001")

    assert len(provider.related_calls) == 1
    assert completed.last()["cached"] is True


def test_related_ignores_invalid_ids(tmp_path, bus, runner):
    provider = FakeFeed()
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=False))
    completed = Recorder(bus, "feed.related")

    service.related("trop-court")

    assert provider.related_calls == []
    assert completed.events == []


def test_related_failure_stays_in_the_panel(tmp_path, bus, runner):
    provider = FakeFeed()
    provider.fail = True
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=False))
    failed = Recorder(bus, "feed.failed")
    toasts = Recorder(bus, "toast")

    service.related("vid00000001")

    assert failed.last()["section"] == "related"
    assert failed.last()["message"] == "YouTube est injoignable."
    assert toasts.events == []


def test_failure_publishes_error_and_toast(tmp_path, bus, runner):
    provider = FakeFeed()
    provider.fail = True
    service = build(tmp_path, bus, runner, provider, SimpleNamespace(connected=True))
    failed = Recorder(bus, "feed.failed")
    toasts = Recorder(bus, "toast")

    service.home()

    assert failed.last()["section"] == "home"
    assert failed.last()["message"] == "YouTube est injoignable."
    assert toasts.last()["kind"] == "error"


def test_logout_clears_the_cache(tmp_path, bus, runner):
    provider = FakeFeed()
    status = SimpleNamespace(connected=True)
    service = build(tmp_path, bus, runner, provider, status)
    service.home()
    assert provider.home_calls == 1

    bus.publish("account.changed", info=AccountInfo(connected=False))
    status.connected = False
    service.home()
    assert provider.home_calls == 1  # signed out: no request

    status.connected = True
    service.home()
    assert provider.home_calls == 2  # cache cleared by the logout
