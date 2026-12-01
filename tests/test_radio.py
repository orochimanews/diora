"""Radio feature tests: catalogue parsing, favourites and recording naming."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from diora.adapters.radio.radio_browser import RadioBrowserClient, parse_stations
from diora.adapters.radio.resolver import RadioStreamResolver
from diora.adapters.resolver_router import SourceRouter
from diora.adapters.storage.cache import TtlCache
from diora.adapters.storage.json_store import JsonStore
from diora.adapters.storage.radio_favorites_store import RadioFavoritesStore
from diora.core.errors import MediaSourceError, StreamResolveError
from diora.domain.models import MediaMode, PlaybackState, PlaybackStatus, ResolvedStream, Track
from diora.services.radio_service import RadioService, _extension, _slug
from diora.ui.views.radio_view import (
    RadioView,
    _country_label,
    _ensure_values,
    _language_label,
)
from tests.conftest import Recorder


def station(index: int = 1, **overrides) -> Track:
    values = {
        "id": f"https://radio.example/{index}",
        "title": f"Radio {index}",
        "channel": "France · jazz",
        "source": "radio",
        "codec": "mp3",
    }
    values.update(overrides)
    return Track(**values)


class FakeProvider:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int, str, str, str]] = []
        self.filter_calls: list[tuple[str, int]] = []
        self.fail = False
        self.filters_fail = False

    def search(
        self,
        query: str,
        limit: int,
        *,
        country: str = "",
        language: str = "",
        tag: str = "",
    ) -> list[Track]:
        self.calls.append((query, limit, country, language, tag))
        if self.fail:
            raise MediaSourceError("catalogue indisponible")
        return [station(index) for index in range(limit)]

    def countries(self, limit: int) -> list[str]:
        self.filter_calls.append(("countries", limit))
        if self.filters_fail:
            raise MediaSourceError("liste indisponible")
        return ["France", "Germany"]

    def languages(self, limit: int) -> list[str]:
        self.filter_calls.append(("languages", limit))
        return ["french", "english"]

    def tags(self, limit: int) -> list[str]:
        self.filter_calls.append(("tags", limit))
        return ["jazz", "news"]


class FakePlayback:
    def __init__(self) -> None:
        self.state = PlaybackState()
        self.is_recording = False
        self.recording_path: str | None = None
        self.started: list[str] = []
        self.stopped = 0

    def start_recording(self, path) -> None:
        self.started.append(str(path))
        self.is_recording = True
        self.recording_path = str(path)

    def stop_recording(self) -> None:
        self.stopped += 1
        self.is_recording = False
        self.recording_path = None


class FakeDownloads:
    def __init__(self) -> None:
        self.registered = []

    def register(self, media) -> None:
        self.registered.append(media)


def build(tmp_path, bus, runner, playback=None, provider=None, downloads=None):
    provider = provider or FakeProvider()
    service = RadioService(
        provider=provider,
        store=RadioFavoritesStore(JsonStore(tmp_path / "radio.json")),
        cache=TtlCache(JsonStore(tmp_path / "cache.json")),
        runner=runner,
        bus=bus,
        playback=playback or FakePlayback(),
        recordings_dir=tmp_path / "recordings",
        downloads=downloads,
        limit=5,
    )
    return service, provider


# --------------------------------------------------------------- catalogue
def test_parse_stations_maps_playable_entries_and_deduplicates():
    tracks = parse_stations(
        [
            {
                "name": "  Jazz FM ",
                "url_resolved": "https://radio.example/jazz",
                "country": "France",
                "tags": "jazz, smooth, soul, extra",
                "codec": "MP3",
                "bitrate": 128,
                "favicon": "https://radio.example/icon.png",
            },
            {
                "name": "Duplicate",
                "url_resolved": "https://radio.example/jazz",
            },
            {"name": "No URL"},
            "not a station",
            {
                "name": "HLS Station",
                "url": "https://radio.example/live.m3u8",
                "hls": 1,
                "codec": "AAC",
            },
        ],
        10,
    )

    assert [track.title for track in tracks] == ["Jazz FM", "HLS Station"]
    first = tracks[0]
    assert first.source == "radio"
    assert first.id == "https://radio.example/jazz"
    assert first.codec == "mp3"
    assert first.channel == "France · jazz, smooth, soul · 128 kb/s"
    assert first.thumbnail == "https://radio.example/icon.png"
    assert tracks[1].codec == "hls"
    assert tracks[1].channel == ""


def test_parse_stations_respects_the_limit_and_rejects_bad_shapes():
    payload = [
        {"name": str(index), "url_resolved": f"https://radio.example/{index}"}
        for index in range(10)
    ]
    assert len(parse_stations(payload, 3)) == 3
    with pytest.raises(MediaSourceError):
        parse_stations({"not": "a list"}, 3)


def test_missing_or_invalid_stream_is_rejected():
    tracks = parse_stations(
        [
            {"name": "Bad", "url_resolved": "ftp://example/stream"},
            {"name": "Good", "url_resolved": "http://example/stream"},
        ],
        10,
    )
    assert [track.title for track in tracks] == ["Good"]


# --------------------------------------------------------------- search query
def _entry(name: str, url: str) -> dict:
    return {"name": name, "url_resolved": url, "codec": "MP3"}


def test_client_applies_country_and_language_and_falls_back_to_tags():
    client = RadioBrowserClient()
    urls: list[str] = []

    def fake(url: str):
        urls.append(url)
        params = parse_qs(urlparse(url).query)
        if "name" in params:
            return [_entry("Jazz FM", "https://radio.example/jazz")]
        if "tag" in params:
            return [
                _entry("All Jazz", "https://radio.example/all-jazz"),
                _entry("Jazz FM", "https://radio.example/jazz"),
            ]
        return []

    client._get_json = fake  # type: ignore[method-assign]
    tracks = client.search("jazz", 10, country="France", language="french")

    assert [track.title for track in tracks] == ["Jazz FM", "All Jazz"]
    first = parse_qs(urlparse(urls[0]).query)
    assert first["name"] == ["jazz"]
    assert first["country"] == ["France"]
    assert first["language"] == ["french"]
    second = parse_qs(urlparse(urls[1]).query)
    assert second["tag"] == ["jazz"]
    assert "name" not in second


def test_client_does_not_duplicate_the_text_query_when_a_tag_filter_is_set():
    client = RadioBrowserClient()
    urls: list[str] = []

    def fake(url: str):
        urls.append(url)
        return [_entry("Smooth", "https://radio.example/smooth")]

    client._get_json = fake  # type: ignore[method-assign]
    client.search("jazz", 10, tag="smooth")

    assert len(urls) == 1
    params = parse_qs(urlparse(urls[0]).query)
    assert params["name"] == ["jazz"]
    assert params["tag"] == ["smooth"]


def test_client_keeps_name_matches_when_the_tag_fallback_fails():
    client = RadioBrowserClient()
    calls = 0

    def fake(url: str):
        nonlocal calls
        calls += 1
        if calls == 1:
            return [_entry("Jazz FM", "https://radio.example/jazz")]
        raise MediaSourceError("fallback down")

    client._get_json = fake  # type: ignore[method-assign]
    tracks = client.search("jazz", 10)

    assert [track.title for track in tracks] == ["Jazz FM"]
    assert calls == 2


def test_client_without_text_lists_popular_or_filtered_stations():
    client = RadioBrowserClient()
    urls: list[str] = []

    def fake(url: str):
        urls.append(url)
        return [_entry("Pop", "https://radio.example/pop")]

    client._get_json = fake  # type: ignore[method-assign]

    assert client.search("", 10)
    params = parse_qs(urlparse(urls[0]).query)
    assert "name" not in params and "tag" not in params and "country" not in params

    assert client.search("", 10, country="France")
    params = parse_qs(urlparse(urls[1]).query)
    assert params["country"] == ["France"]


def test_client_parses_country_language_and_tag_lists():
    client = RadioBrowserClient()

    def fake(url: str):
        if "/countries" in url:
            return [
                {"name": "France", "stationcount": 3080},
                {"name": "Empty", "stationcount": 0},
                {"name": "", "stationcount": 5},
            ]
        if "/languages" in url:
            return [{"name": "french", "stationcount": 3036}]
        return [{"name": "jazz", "stationcount": 2768}]

    client._get_json = fake  # type: ignore[method-assign]

    assert client.countries(10) == ["France"]
    assert client.languages(10) == ["french"]
    assert client.tags(10) == ["jazz"]


# --------------------------------------------------------------- filter menus
class FakeMenu:
    def __init__(self, default: str) -> None:
        self.value = default
        self.values: list[str] = []

    def get(self) -> str:
        return self.value

    def configure(self, values: list[str]) -> None:
        self.values = list(values)

    def set(self, value: str) -> None:
        self.value = value


def test_japan_is_added_and_pinned_below_france_in_both_menus():
    countries = _ensure_values(["The United States", "France", "Germany"], ("France", "Japan"))
    country_menu = FakeMenu("Tous les pays")
    country_map: dict[str, str] = {}
    RadioView._set_filter_options(
        country_menu,  # type: ignore[arg-type]
        "Tous les pays",
        countries,
        country_map,
        _country_label,
        priority=("France", "Japon"),
    )
    assert country_menu.values == [
        "Tous les pays",
        "France",
        "Japon",
        "The United States",
        "Germany",
    ]
    assert country_map["Japon"] == "Japan"

    languages = _ensure_values(["english", "french", "german"], ("french", "japanese"))
    language_menu = FakeMenu("Toutes les langues")
    language_map: dict[str, str] = {}
    RadioView._set_filter_options(
        language_menu,  # type: ignore[arg-type]
        "Toutes les langues",
        languages,
        language_map,
        _language_label,
        priority=("Français", "Japonais"),
    )
    assert language_menu.values == [
        "Toutes les langues",
        "Français",
        "Japonais",
        "English",
        "German",
    ]
    assert language_map["Japonais"] == "japanese"


# --------------------------------------------------------------- favourites
def test_favorites_are_deduplicated_persisted_and_removable(tmp_path):
    path = tmp_path / "radio.json"
    store = RadioFavoritesStore(JsonStore(path))
    first = station(1)
    second = station(2)

    assert store.add(first)
    assert not store.add(first)
    assert store.add(second)
    assert [item.id for item in store.all()] == [second.id, first.id]

    reloaded = RadioFavoritesStore(JsonStore(path))
    assert [item.id for item in reloaded.all()] == [second.id, first.id]
    assert reloaded.has(first.id)
    assert reloaded.remove(first.id)
    assert not reloaded.remove(first.id)
    assert [item.id for item in reloaded.all()] == [second.id]


def test_service_publishes_search_and_favourites_events(tmp_path, bus, runner):
    service, provider = build(tmp_path, bus, runner)
    completed = Recorder(bus, "radio.completed")
    failed = Recorder(bus, "radio.failed")
    changed = Recorder(bus, "radio.favorites_changed")
    toasts = Recorder(bus, "toast")

    service.search("  jazz   fm ")
    assert provider.calls == [("jazz fm", 5, "", "", "")]
    assert len(completed.last()["tracks"]) == 5
    assert completed.last()["cached"] is False

    service.search("jazz fm")
    assert len(provider.calls) == 1
    assert completed.last()["cached"] is True

    service.search("jazz fm", country="France", tag="jazz")
    assert provider.calls[-1] == ("jazz fm", 5, "France", "", "jazz")
    assert completed.last()["cached"] is False

    service.search("jazz fm")
    assert completed.last()["cached"] is True

    track = station(9)
    assert service.add_favorite(track)
    assert service.is_favorite(track.id)
    assert changed.events
    assert toasts.last()["kind"] == "success"
    assert not service.add_favorite(track)

    assert not service.toggle_favorite(track)
    assert not service.is_favorite(track.id)
    assert len(service.favorites()) == 0

    provider.fail = True
    service.search("boom")
    assert failed.last()["message"] == "catalogue indisponible"
    assert toasts.last()["kind"] == "error"


def test_filters_are_loaded_published_and_cached(tmp_path, bus, runner):
    service, provider = build(tmp_path, bus, runner)
    ready = Recorder(bus, "radio.filters_ready")

    service.load_filters()

    assert provider.filter_calls == [
        ("countries", 50),
        ("languages", 50),
        ("tags", 50),
    ]
    assert ready.last()["countries"] == ["France", "Germany"]
    assert ready.last()["languages"] == ["french", "english"]
    assert ready.last()["tags"] == ["jazz", "news"]

    # A second service reads the persisted cache instead of the network.
    second, second_provider = build(tmp_path, bus, runner)
    second.load_filters()
    assert second_provider.filter_calls == []
    assert ready.last()["countries"] == ["France", "Germany"]


def test_empty_text_search_is_not_treated_as_an_empty_list(tmp_path, bus, runner):
    service, provider = build(tmp_path, bus, runner)
    completed = Recorder(bus, "radio.completed")

    service.search("", country="France", tag="jazz")

    assert provider.calls[-1] == ("", 5, "France", "", "jazz")
    assert len(completed.last()["tracks"]) == 5


def test_one_failed_filter_list_does_not_hide_the_others(tmp_path, bus, runner):
    provider = FakeProvider()
    provider.filters_fail = True
    service, _provider = build(tmp_path, bus, runner, provider=provider)
    ready = Recorder(bus, "radio.filters_ready")

    service.load_filters()

    assert ready.last()["countries"] == []
    assert ready.last()["languages"] == ["french", "english"]
    assert ready.last()["tags"] == ["jazz", "news"]

    # A partial result is not cached: the next visit retries the failed list.
    service.load_filters()
    assert len(provider.filter_calls) == 6


# ---------------------------------------------------------------- recording
def test_recording_path_uses_codec_and_a_safe_name(tmp_path, bus, runner):
    service, _provider = build(tmp_path, bus, runner)
    track = station(title="Radio Énergie / 100% Hits", codec="aac")

    path = service.recording_path_for(track, now=1767225600.0)

    assert path.parent == tmp_path / "recordings"
    assert path.suffix == ".aac"
    assert path.name.startswith("Radio-Energie-100-Hits-")
    assert _slug("   ") == "radio"
    assert _extension(station(codec="hls")) == "ts"
    assert _extension(station(codec="opus")) == "opus"
    assert _extension(station(codec="unknown")) == "mp3"


def test_toggle_recording_requires_a_playing_radio(tmp_path, bus, runner):
    playback = FakePlayback()
    service, _provider = build(tmp_path, bus, runner, playback)
    toasts = Recorder(bus, "toast")

    service.toggle_recording()
    assert playback.started == []
    assert toasts.last()["kind"] == "info"

    playback.state = PlaybackState(
        status=PlaybackStatus.PLAYING,
        track=Track(id="abc", title="Video", source="youtube"),
    )
    service.toggle_recording()
    assert playback.started == []

    playback.state = PlaybackState(
        status=PlaybackStatus.PLAYING,
        track=station(title="Jazz"),
    )
    service.toggle_recording()
    assert len(playback.started) == 1
    assert Path(playback.started[0]).parent == tmp_path / "recordings"
    assert toasts.last()["kind"] == "success"

    service.toggle_recording()
    assert playback.stopped == 1
    assert not playback.is_recording


def test_finished_recording_is_indexed_for_the_local_tab(tmp_path, bus, runner):
    playback = FakePlayback()
    downloads = FakeDownloads()
    service, _provider = build(tmp_path, bus, runner, playback, downloads=downloads)
    track = station(title="Jazz FM", channel="France · jazz")
    playback.state = PlaybackState(status=PlaybackStatus.PLAYING, track=track)

    service.toggle_recording()
    path = Path(playback.started[0])
    path.write_bytes(b"ID3" + b"x" * 4096)

    playback.stop_recording()
    bus.publish("player.recording", recording=False, path=str(path))

    assert len(downloads.registered) == 1
    media = downloads.registered[0]
    assert media.path == str(path)
    assert media.title == "Jazz FM"
    assert media.channel == "France · jazz"
    assert media.mode is MediaMode.AUDIO
    assert media.size_bytes > 4000


# ------------------------------------------------------------------- router
class FakeResolver:
    def __init__(self, name: str) -> None:
        self.name = name
        self.calls: list[Track] = []

    def resolve(self, track: Track, mode: MediaMode = MediaMode.AUDIO) -> ResolvedStream:
        self.calls.append(track)
        return ResolvedStream(url=f"https://stream/{self.name}/{track.id}")


def test_router_sends_radio_to_its_own_resolver():
    radio = FakeResolver("radio")
    fallback = FakeResolver("youtube")
    router = SourceRouter({"radio": radio}, fallback)

    radio_track = station()
    youtube_track = Track(id="abc", title="Video")

    assert router.resolve(radio_track).url.startswith("https://stream/radio/")
    assert router.resolve(youtube_track).url.startswith("https://stream/youtube/")
    assert radio.calls == [radio_track]
    assert fallback.calls == [youtube_track]


def test_radio_resolver_rejects_a_non_http_url():
    with pytest.raises(StreamResolveError):
        RadioStreamResolver().resolve(Track(id="file.mp3", title="Bad", source="radio"))
