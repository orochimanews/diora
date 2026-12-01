from __future__ import annotations

import pytest

from diora.adapters.youtube.ytdlp_client import (
    QUALITY_FORMATS,
    VIDEO_FORMATS,
    YtDlpSource,
    _friendly_error,
)
from diora.domain.models import Track


class _FakeYdl:
    """Minimal stand-in for yt_dlp.YoutubeDL used by YtDlpSource.search."""

    entries: list[dict] = []

    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def extract_info(self, url, download=False):
        return {"entries": self.entries}


def test_search_drops_channels_and_playlists(tmp_path, monkeypatch):
    entries = [
        {
            "id": "UCQt9awGIFZeldFsATZNeJag",
            "title": "ROSALÍA",
            "_type": "url",
            "ie_key": "YoutubeTab",
        },
        {
            "id": "htQBS2Ikz6c",
            "title": "ROSALÍA - Berghain",
            "_type": "url",
            "ie_key": "Youtube",
            "duration": 207,
        },
        {
            "id": "PLabc123456789",
            "title": "Playlist",
            "_type": "url",
            "ie_key": "Youtube",
        },
    ]
    _FakeYdl.entries = entries
    monkeypatch.setattr("diora.adapters.youtube.ytdlp_client.yt_dlp.YoutubeDL", _FakeYdl)

    tracks = YtDlpSource(cache_dir=tmp_path).search("rosalia", 25)

    assert [track.id for track in tracks] == ["htQBS2Ikz6c"]
    assert tracks[0].duration == 207.0



def test_track_from_flat_entry():
    track = Track.from_youtube_entry(
        {
            "id": "abc123",
            "title": "  My song  ",
            "channel": "Artist",
            "duration": 245,
        }
    )
    assert track.id == "abc123"
    assert track.title == "My song"
    assert track.channel == "Artist"
    assert track.duration == 245.0
    assert track.watch_url == "https://www.youtube.com/watch?v=abc123"


def test_track_from_entry_without_duration():
    track = Track.from_youtube_entry({"id": "x", "title": "Live"})
    assert track.duration is None
    assert track.channel == ""


def test_track_serialisation_round_trip():
    track = Track(
        id="x",
        title="T",
        channel="C",
        duration=12.0,
        thumbnail="https://i.ytimg.com/vi/x/mqdefault.jpg",
    )
    assert Track.from_dict(track.to_dict()) == track


def test_flat_entry_keeps_the_smallest_useful_thumbnail():
    track = Track.from_youtube_entry(
        {
            "id": "abc123",
            "title": "Song",
            "thumbnails": [
                {"url": "https://img/small.jpg", "width": 120},
                {"url": "https://img/medium.jpg", "width": 320},
                {"url": "https://img/large.jpg", "width": 1280},
            ],
        }
    )
    assert track.thumbnail == "https://img/medium.jpg"


def test_quality_formats_are_valid_selectors():
    assert set(QUALITY_FORMATS) == {"best", "medium", "low"}
    for selector in QUALITY_FORMATS.values():
        assert "bestaudio" in selector


def test_video_formats_pair_picture_and_sound():
    assert set(VIDEO_FORMATS) == {"best", "medium", "low"}
    for selector in VIDEO_FORMATS.values():
        # A video-only DASH format would give a picture with no sound: always ask
        # for the audio track too, and keep a sound-only fallback.
        assert "bestvideo[height<=" in selector
        assert "+bestaudio" in selector
        assert selector.endswith("/bestaudio")


@pytest.mark.parametrize(
    ("message", "expected_fragment"),
    [
        ("ERROR: Sign in to confirm you're not a bot", "vérification"),
        ("Private video", "privée"),
        ("Requested format is not available", "yt-dlp"),
        ("HTTP Error 403: Forbidden", "403"),
        ("getaddrinfo failed", "Connexion"),
        ("Unsupported URL: https://x", "lien"),
    ],
)
def test_friendly_errors_are_actionable(message, expected_fragment):
    text = _friendly_error(Exception(message))
    assert expected_fragment in text
    assert len(text) < 250
