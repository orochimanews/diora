from __future__ import annotations

import pytest

from diora.adapters.youtube.ytdlp_client import QUALITY_FORMATS, _friendly_error
from diora.domain.models import Track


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
    track = Track(id="x", title="T", channel="C", duration=12.0)
    assert Track.from_dict(track.to_dict()) == track


def test_quality_formats_are_valid_selectors():
    assert set(QUALITY_FORMATS) == {"best", "medium", "low"}
    for selector in QUALITY_FORMATS.values():
        assert "bestaudio" in selector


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
