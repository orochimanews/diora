from __future__ import annotations

from pathlib import Path

import pytest

from diora.adapters.storage.json_store import JsonStore
from diora.adapters.storage.local_media_store import LocalMediaStore
from diora.adapters.youtube.downloader import YtDlpDownloader, _find_result, _safe_stem
from diora.adapters.youtube.ytdlp_client import YtDlpSource
from diora.core.errors import DownloadError, StreamResolveError
from diora.domain.models import LocalMedia, MediaMode, Track
from diora.services.download_service import DownloadService
from tests.conftest import Recorder


class FakeDownloader:
    def __init__(self, folder: Path, fail: Exception | None = None) -> None:
        self.folder = folder
        self.fail = fail
        self.calls: list[tuple[str, MediaMode]] = []

    def download(self, track, mode, on_progress=None):
        self.calls.append((track.id, mode))
        if on_progress is not None:
            on_progress(0.25)
            on_progress(1.0)
        if self.fail is not None:
            raise self.fail
        suffix = ".mp3" if mode is MediaMode.AUDIO else ".mp4"
        path = self.folder / f"{track.id}{suffix}"
        path.write_bytes(b"x" * 4096)
        return path


def make_service(tmp_path, bus, runner, downloader=None):
    folder = tmp_path / "downloads"
    folder.mkdir(exist_ok=True)
    downloader = downloader or FakeDownloader(folder)
    store = LocalMediaStore(JsonStore(tmp_path / "downloads.json"))
    return DownloadService(downloader, store, runner, bus), downloader, folder


def make_track() -> Track:
    return Track(
        id="abc12345678",
        title="My song",
        channel="Artist",
        duration=200.0,
        thumbnail="https://img/cover.jpg",
    )


def test_download_saves_the_file_and_the_index(tmp_path, bus, runner):
    service, downloader, folder = make_service(tmp_path, bus, runner)
    completed = Recorder(bus, "downloads.completed")
    changed = Recorder(bus, "downloads.changed")
    toasts = Recorder(bus, "toast")

    assert service.download(make_track(), MediaMode.AUDIO)

    media = service.all()
    assert len(media) == 1
    assert media[0].path == str(folder / "abc12345678.mp3")
    assert Path(media[0].path).is_file()
    assert media[0].mode is MediaMode.AUDIO
    assert media[0].size_bytes == 4096
    assert media[0].video_id == "abc12345678"
    assert completed.last()["path"] == media[0].path
    assert changed.events
    assert toasts.last()["kind"] == "success"
    assert downloader.calls == [("abc12345678", MediaMode.AUDIO)]


def test_downloading_twice_is_reported_without_a_second_file(tmp_path, bus, runner):
    service, downloader, _folder = make_service(tmp_path, bus, runner)
    toasts = Recorder(bus, "toast")

    assert service.download(make_track(), MediaMode.AUDIO)
    assert not service.download(make_track(), MediaMode.AUDIO)

    assert len(downloader.calls) == 1
    assert len(service.all()) == 1
    assert toasts.last()["kind"] == "info"


def test_audio_and_video_are_separate_downloads(tmp_path, bus, runner):
    service, downloader, _folder = make_service(tmp_path, bus, runner)

    assert service.download(make_track(), MediaMode.AUDIO)
    assert service.download(make_track(), MediaMode.VIDEO)

    assert len(downloader.calls) == 2
    assert {item.mode for item in service.all()} == {MediaMode.AUDIO, MediaMode.VIDEO}


def test_remove_deletes_the_file_and_the_entry(tmp_path, bus, runner):
    service, _downloader, _folder = make_service(tmp_path, bus, runner)
    changed = Recorder(bus, "downloads.changed")
    assert service.download(make_track(), MediaMode.AUDIO)
    media = service.all()[0]

    assert service.remove(media)

    assert not Path(media.path).exists()
    assert service.all() == []
    assert changed.events


def test_failure_is_reported_and_leaves_no_entry(tmp_path, bus, runner):
    folder = tmp_path / "downloads"
    folder.mkdir()
    failing = FakeDownloader(folder, fail=DownloadError("ffmpeg est introuvable."))
    service, _downloader, _folder = make_service(tmp_path, bus, runner, failing)
    failed = Recorder(bus, "downloads.failed")
    toasts = Recorder(bus, "toast")

    assert service.download(make_track(), MediaMode.AUDIO)

    assert service.all() == []
    assert failed.last()["message"] == "ffmpeg est introuvable."
    assert toasts.last()["kind"] == "error"


def test_local_media_round_trip():
    media = LocalMedia(
        path=r"C:\Download\Song.mp4",
        title="Song",
        channel="Artist",
        duration=12.5,
        thumbnail="https://img/cover.jpg",
        mode=MediaMode.VIDEO,
        size_bytes=1234,
        created_at=1700000000.0,
        video_id="abc12345678",
    )
    assert LocalMedia.from_dict(media.to_dict()) == media
    assert LocalMedia.from_dict({"path": "x", "mode": "nope"}).mode is MediaMode.AUDIO


def test_corrupted_entries_are_skipped(tmp_path):
    path = tmp_path / "downloads.json"
    path.write_text(
        '{"media": [{"path": "ok.mp3", "title": "Bien"}, {"title": "sans chemin"}, "bad"]}',
        encoding="utf-8",
    )
    store = LocalMediaStore(JsonStore(path))
    assert [item.path for item in store.all()] == ["ok.mp3"]


def test_local_file_resolution_follows_the_file_kind(tmp_path):
    source = YtDlpSource(cache_dir=tmp_path / "cache")
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"x")
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")

    audio_track = Track(id=str(audio), title="Song", source="local")
    video_track = Track(id=str(video), title="Clip", source="local")

    assert source.resolve(audio_track, MediaMode.AUDIO).mode is MediaMode.AUDIO
    assert source.resolve(audio_track, MediaMode.VIDEO).mode is MediaMode.AUDIO
    assert source.resolve(video_track, MediaMode.VIDEO).mode is MediaMode.VIDEO
    assert source.resolve(video_track, MediaMode.AUDIO).mode is MediaMode.AUDIO


def test_missing_local_file_raises_a_friendly_error(tmp_path):
    source = YtDlpSource(cache_dir=tmp_path / "cache")
    track = Track(id=str(tmp_path / "gone.mp3"), title="Gone", source="local")
    with pytest.raises(StreamResolveError, match="introuvable"):
        source.resolve(track, MediaMode.AUDIO)


def test_safe_stem_removes_forbidden_characters():
    stem = _safe_stem('A/B: "C"', "abc12345678")
    assert "/" not in stem and ":" not in stem and '"' not in stem
    assert stem.endswith("[abc12345678]")


def test_result_lookup_treats_brackets_literally(tmp_path):
    base = tmp_path / "A song [abc12345678]"
    expected = tmp_path / "A song [abc12345678].mp3"
    expected.write_bytes(b"x")
    assert _find_result(base, ".mp3") == expected


def test_download_without_ffmpeg_fails_before_touching_the_network(tmp_path, monkeypatch):
    monkeypatch.setattr("diora.adapters.youtube.downloader.shutil.which", lambda _name: None)
    downloader = YtDlpDownloader(tmp_path / "downloads", ffmpeg_path=None)
    with pytest.raises(DownloadError, match="ffmpeg"):
        downloader.download(make_track(), MediaMode.AUDIO)
