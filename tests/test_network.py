"""Tests that talk to YouTube. Opt-in: ``uv run pytest -m network``.

They are skipped by default because YouTube changes often: a failure here can
mean "yt-dlp needs an update", not "Diora is broken".
"""

from __future__ import annotations

import pytest

from diora.adapters.youtube.ytdlp_client import YtDlpSource

pytestmark = pytest.mark.network


@pytest.fixture(scope="module")
def source(tmp_path_factory) -> YtDlpSource:
    return YtDlpSource(cache_dir=tmp_path_factory.mktemp("ytdlp"))


def test_search_returns_playable_tracks(source, tmp_path):
    tracks = source.search("lofi hip hop", limit=5)
    assert tracks, "no results returned"
    assert all(track.id for track in tracks)
    assert tracks[0].title
    stream = source.resolve(tracks[0])
    assert stream.url.startswith("http")
