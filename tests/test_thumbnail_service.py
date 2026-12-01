from __future__ import annotations

from diora.core.errors import MediaSourceError
from diora.domain.models import Track
from diora.services.thumbnail_service import ThumbnailService

TRACK = Track(id="dQw4w9WgXcQ", title="T", thumbnail="https://i.ytimg.com/vi/x/mqdefault.jpg")


class _FakeDownloader:
    data = b"\xff\xd8fake-jpeg"

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[str] = []
        self._fail = fail

    def download(self, track: Track) -> bytes:
        self.calls.append(track.id)
        if self._fail:
            raise MediaSourceError("Miniature indisponible.")
        return self.data


def test_request_downloads_once_then_serves_the_cache(tmp_path, bus, runner):
    events: list[dict] = []
    bus.subscribe("thumbnail.ready", lambda **payload: events.append(payload))
    downloader = _FakeDownloader()
    service = ThumbnailService(
        tmp_path, bus, runner, enabled=True, downloader=downloader
    )

    service.request(TRACK)

    path = service.path_for(TRACK)
    assert path.read_bytes() == downloader.data
    assert events == [{"track_id": TRACK.id, "path": str(path)}]

    # A second list showing the same track reuses the file, even after it was
    # written, and still receives the event (the UI may have been rebuilt).
    service.request(TRACK)
    assert downloader.calls == [TRACK.id]
    assert len(events) == 2


def test_disabled_service_never_touches_the_network(tmp_path, bus, runner):
    downloader = _FakeDownloader()
    service = ThumbnailService(
        tmp_path, bus, runner, enabled=False, downloader=downloader
    )

    service.request(TRACK)

    assert downloader.calls == []
    assert not service.path_for(TRACK).exists()


def test_failure_is_not_retried_for_every_list_rebuild(tmp_path, bus, runner):
    events: list[dict] = []
    bus.subscribe("thumbnail.ready", lambda **payload: events.append(payload))
    downloader = _FakeDownloader(fail=True)
    service = ThumbnailService(
        tmp_path, bus, runner, enabled=True, downloader=downloader
    )

    service.request(TRACK)
    service.request(TRACK)

    assert downloader.calls == [TRACK.id]
    assert events == []


def test_clear_removes_cached_covers_and_allows_a_retry(tmp_path, bus, runner):
    downloader = _FakeDownloader()
    service = ThumbnailService(
        tmp_path, bus, runner, enabled=True, downloader=downloader
    )
    service.request(TRACK)
    assert service.path_for(TRACK).is_file()

    service.clear()
    service.request(TRACK)

    assert downloader.calls == [TRACK.id, TRACK.id]
    assert service.path_for(TRACK).is_file()


def test_cache_file_name_is_safe_for_odd_ids(tmp_path, bus, runner):
    service = ThumbnailService(
        tmp_path, bus, runner, enabled=True, downloader=_FakeDownloader()
    )
    track = Track(id="../../evil:id", title="T")

    path = service.path_for(track)

    assert path.parent == tmp_path / "thumbnails"
    assert ".." not in path.name
    assert ":" not in path.name
