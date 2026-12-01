from __future__ import annotations

import pytest

from diora.adapters.youtube.innertube import InnertubeClient
from diora.adapters.youtube.innertube_parse import (
    _count,
    _parse_playlists,
    _parse_videos,
    _seconds,
)
from diora.core.errors import MediaSourceError


def _home_payload() -> dict:
    return {
        "contents": {
            "twoColumnBrowseResultsRenderer": {
                "tabs": [
                    {
                        "tabRenderer": {
                            "content": {
                                "sectionListRenderer": {
                                    "contents": [
                                        {
                                            "itemSectionRenderer": {
                                                "contents": [
                                                    {
                                                        "shelfRenderer": {
                                                            "content": {
                                                                "horizontalListRenderer": {
                                                                    "items": [
                                                                        {
                                                                            "richItemRenderer": {
                                                                                "content": {
                                                                                    "videoRenderer": {
                                                                                        "videoId": "dQw4w9WgXcQ",
                                                                                        "title": {
                                                                                            "runs": [
                                                                                                {
                                                                                                    "text": "Never Gonna Give You Up"
                                                                                                }
                                                                                            ]
                                                                                        },
                                                                                        "ownerText": {
                                                                                            "runs": [{"text": "Rick Astley"}]
                                                                                        },
                                                                                        "lengthText": {"simpleText": "3:33"},
                                                                                        "thumbnail": {
                                                                                            "thumbnails": [
                                                                                                {
                                                                                                    "url": "https://img/small.jpg",
                                                                                                    "width": 120,
                                                                                                },
                                                                                                {
                                                                                                    "url": "https://img/medium.jpg",
                                                                                                    "width": 320,
                                                                                                },
                                                                                            ]
                                                                                        },
                                                                                    }
                                                                                }
                                                                            }
                                                                        },
                                                                        {
                                                                            "richItemRenderer": {
                                                                                "content": {
                                                                                    "lockupViewModel": {
                                                                                        "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
                                                                                        "contentId": "abcdefghijk",
                                                                                        "metadata": {
                                                                                            "lockupMetadataViewModel": {
                                                                                                "title": {
                                                                                                    "content": "Lockup song"
                                                                                                },
                                                                                                "metadata": {
                                                                                                    "contentMetadataViewModel": {
                                                                                                        "metadataRows": [
                                                                                                            {
                                                                                                                "metadataParts": [
                                                                                                                    {
                                                                                                                        "text": {
                                                                                                                            "content": "Artist"
                                                                                                                        }
                                                                                                                    },
                                                                                                                    {
                                                                                                                        "text": {
                                                                                                                            "content": "1,2 M de vues"
                                                                                                                        }
                                                                                                                    },
                                                                                                                ]
                                                                                                            }
                                                                                                        ]
                                                                                                    }
                                                                                                },
                                                                                            }
                                                                                        },
                                                                                        "contentImage": {
                                                                                            "thumbnailViewModel": {
                                                                                                "image": {
                                                                                                    "sources": [
                                                                                                        {
                                                                                                            "url": "https://img/lockup.jpg",
                                                                                                            "width": 360,
                                                                                                        }
                                                                                                    ]
                                                                                                },
                                                                                                "overlays": [
                                                                                                    {
                                                                                                        "thumbnailOverlayBadgeViewModel": {
                                                                                                            "thumbnailBadges": [
                                                                                                                {
                                                                                                                    "thumbnailBadgeViewModel": {
                                                                                                                        "text": "4:05"
                                                                                                                    }
                                                                                                                }
                                                                                                            ]
                                                                                                        }
                                                                                                    }
                                                                                                ]
                                                                                            }
                                                                                        },
                                                                                    }
                                                                                }
                                                                            }
                                                                        },
                                                                        {
                                                                            "richItemRenderer": {
                                                                                "content": {
                                                                                    "lockupViewModel": {
                                                                                        "contentType": "LOCKUP_CONTENT_TYPE_PLAYLIST",
                                                                                        "contentId": "PLshouldnotappear",
                                                                                    }
                                                                                }
                                                                            }
                                                                        },
                                                                    ]
                                                                }
                                                            }
                                                        }
                                                    }
                                                ]
                                            }
                                        }
                                    ]
                                }
                            }
                        }
                    }
                ]
            }
        }
    }


def test_home_feed_reads_both_renderer_layouts():
    tracks = _parse_videos(_home_payload(), limit=10)

    assert [track.id for track in tracks] == ["dQw4w9WgXcQ", "abcdefghijk"]
    assert tracks[0].title == "Never Gonna Give You Up"
    assert tracks[0].channel == "Rick Astley"
    assert tracks[0].duration == 213.0
    assert tracks[0].thumbnail == "https://img/medium.jpg"
    assert tracks[1].title == "Lockup song"
    assert tracks[1].channel == "Artist"
    assert tracks[1].duration == 245.0
    assert tracks[1].thumbnail == "https://img/lockup.jpg"


def test_home_feed_honours_the_limit():
    assert len(_parse_videos(_home_payload(), limit=1)) == 1


def test_videos_are_deduplicated():
    payload = {
        "a": {"videoRenderer": {"videoId": "dQw4w9WgXcQ", "title": {"simpleText": "A"}}},
        "b": {"compactVideoRenderer": {"videoId": "dQw4w9WgXcQ", "title": {"simpleText": "B"}}},
    }
    assert [track.id for track in _parse_videos(payload, 10)] == ["dQw4w9WgXcQ"]


def test_shorts_are_playable():
    payload = {
        "reelItemRenderer": {
            "videoId": "short000001",
            "headline": {"simpleText": "Un short"},
        }
    }
    tracks = _parse_videos(payload, 10)
    assert tracks[0].id == "short000001"
    assert tracks[0].title == "Un short"


def test_lockup_duration_reads_the_bottom_overlay():
    payload = {
        "lockupViewModel": {
            "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
            "contentId": "abcdefghijk",
            "metadata": {
                "lockupMetadataViewModel": {
                    "title": {"content": "Vidéo"},
                    "metadata": {
                        "contentMetadataViewModel": {
                            "metadataRows": [
                                {"metadataParts": [{"text": {"content": "Chaîne"}}]}
                            ]
                        }
                    },
                }
            },
            "contentImage": {
                "thumbnailViewModel": {
                    "overlays": [
                        {
                            "thumbnailBottomOverlayViewModel": {
                                "badges": [
                                    {"thumbnailBadgeViewModel": {"text": "9:04"}}
                                ]
                            }
                        }
                    ]
                }
            },
        }
    }
    tracks = _parse_videos(payload, 10)
    assert tracks[0].duration == 544.0


def test_promoted_cards_are_skipped():
    payload = {
        "lockupViewModel": {
            "contentId": "abcdefghijk",
            "contentImage": {},
            "metadata": {"feedAdMetadataViewModel": {"interaction": {}}},
        }
    }
    assert _parse_videos(payload, 10) == []


def test_playlists_feed_reads_renderers_and_lockups():
    payload = {
        "items": [
            {
                "gridPlaylistRenderer": {
                    "playlistId": "PL123",
                    "title": {"simpleText": "Mes favoris"},
                    "videoCountText": {"runs": [{"text": "42 vidéos"}]},
                    "shortBylineText": {"runs": [{"text": "Moi"}]},
                }
            },
            {
                "lockupViewModel": {
                    "contentType": "LOCKUP_CONTENT_TYPE_PLAYLIST",
                    "contentId": "PL456",
                    "metadata": {
                        "lockupMetadataViewModel": {
                            "title": {"content": "Mix du soir"},
                            "metadata": {
                                "contentMetadataViewModel": {
                                    "metadataRows": [
                                        {
                                            "metadataParts": [
                                                {"text": {"content": "Moi"}},
                                                {"text": {"content": "1 234 vidéos"}},
                                            ]
                                        }
                                    ]
                                }
                            },
                        }
                    },
                }
            },
            {
                "lockupViewModel": {
                    "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
                    "contentId": "abcdefghijk",
                }
            },
        ]
    }

    playlists = _parse_playlists(payload, limit=10)

    assert [(p.id, p.title, p.count) for p in playlists] == [
        ("PL123", "Mes favoris", 42),
        ("PL456", "Mix du soir", 1234),
    ]
    assert playlists[0].channel == "Moi"


def test_playlist_visibility_and_date_are_not_shown_as_the_owner():
    payload = {
        "lockupViewModel": {
            "contentType": "LOCKUP_CONTENT_TYPE_PLAYLIST",
            "contentId": "PL456",
            "metadata": {
                "lockupMetadataViewModel": {
                    "title": {"content": "Vidéos J'aime"},
                    "metadata": {
                        "contentMetadataViewModel": {
                            "metadataRows": [
                                {
                                    "metadataParts": [
                                        {"text": {"content": "Privée"}},
                                        {"text": {"content": "Playlist"}},
                                    ]
                                },
                                {
                                    "metadataParts": [
                                        {"text": {"content": "Mise à jour aujourd'hui"}}
                                    ]
                                },
                            ]
                        }
                    },
                }
            },
        }
    }
    playlists = _parse_playlists(payload, 10)
    assert playlists[0].channel == ""
    assert playlists[0].title == "Vidéos J'aime"


def test_playlist_items_use_the_playlist_video_renderer():
    payload = {
        "contents": {
            "playlistVideoListRenderer": {
                "contents": [
                    {
                        "playlistVideoRenderer": {
                            "videoId": "vid00000001",
                            "title": {"runs": [{"text": "Premier"}]},
                            "shortBylineText": {"runs": [{"text": "Chaîne"}]},
                            "lengthText": {"simpleText": "2:00"},
                        }
                    }
                ]
            }
        }
    }
    tracks = _parse_videos(payload, 10)
    assert [(t.id, t.title, t.channel, t.duration) for t in tracks] == [
        ("vid00000001", "Premier", "Chaîne", 120.0)
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("3:33", 213.0), ("1:02:03", 3723.0), ("LIVE", None), ("", None), ("12", None)],
)
def test_seconds(text, expected):
    assert _seconds(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("42 vidéos", 42), ("1 234 vidéos", 1234), ("1\u202f234 vidéos", 1234), ("", 0)],
)
def test_count(text, expected):
    assert _count(text) == expected


def test_signed_out_client_refuses_before_any_network_call(tmp_path):
    client = InnertubeClient(cookies_file=tmp_path / "missing.txt", timeout=0.01)
    with pytest.raises(MediaSourceError, match="Connectez-vous"):
        client.home()


def test_related_uses_the_next_payload_and_is_public(monkeypatch):
    client = InnertubeClient()
    calls: list[str] = []

    def fake_next(video_id: str) -> dict:
        calls.append(video_id)
        return {
            "compactVideoRenderer": {
                "videoId": "rel00000001",
                "title": {"simpleText": "Suggestion"},
                "shortBylineText": {"runs": [{"text": "Chaîne"}]},
                "lengthText": {"simpleText": "2:30"},
            }
        }

    monkeypatch.setattr(client, "_next", fake_next)

    tracks = client.related("dQw4w9WgXcQ", limit=5)

    assert calls == ["dQw4w9WgXcQ"]
    assert [(track.id, track.title, track.duration) for track in tracks] == [
        ("rel00000001", "Suggestion", 150.0)
    ]


def test_related_ignores_a_malformed_video_id(monkeypatch):
    client = InnertubeClient()

    def fail(_video_id: str) -> dict:
        raise AssertionError("no network call expected")

    monkeypatch.setattr(client, "_next", fail)
    assert client.related("trop-court") == []
