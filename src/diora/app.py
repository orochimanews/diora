"""Composition root: builds the services and the window, wires them together.

This is the only file allowed to know about every layer. Swapping a source
(YouTube -> radio) or the audio engine means editing this file, not the UI.
"""

from __future__ import annotations

import dataclasses
import logging
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from diora.adapters.audio.mpv_engine import MpvAudioEngine
from diora.adapters.radio.radio_browser import RadioBrowserClient
from diora.adapters.radio.resolver import RadioStreamResolver
from diora.adapters.resolver_router import SourceRouter
from diora.adapters.storage.account_repo import FileAccountRepository
from diora.adapters.storage.cache import TtlCache
from diora.adapters.storage.history_store import HistoryStore
from diora.adapters.storage.json_store import JsonStore
from diora.adapters.storage.local_media_store import LocalMediaStore
from diora.adapters.storage.playlist_store import PlaylistStore
from diora.adapters.storage.radio_favorites_store import RadioFavoritesStore
from diora.adapters.windows.global_hotkey import WindowsGlobalHotkey
from diora.adapters.youtube.downloader import YtDlpDownloader
from diora.adapters.youtube.innertube import InnertubeClient
from diora.adapters.youtube.ytdlp_client import YtDlpSource, installed_version
from diora.config.paths import Paths
from diora.config.settings import Settings
from diora.core.events import EventBus
from diora.core.tasks import TaskRunner
from diora.services.account_service import AccountService
from diora.services.download_service import DownloadService
from diora.services.feed_service import FeedService
from diora.services.history_service import HistoryService
from diora.services.hotkey_service import GlobalHotkeyService
from diora.services.playback_service import PlaybackService
from diora.services.playlist_service import PlaylistService
from diora.services.radio_service import RadioService
from diora.services.search_service import SearchService
from diora.services.thumbnail_service import ThumbnailService
from diora.ui.theme import Theme


@dataclasses.dataclass
class AppContext:
    paths: Paths
    settings: Settings
    theme: Theme
    bus: EventBus
    runner: TaskRunner
    search: SearchService
    playback: PlaybackService
    radio: RadioService
    account: AccountService
    history: HistoryService
    playlists: PlaylistService
    feed: FeedService
    thumbnails: ThumbnailService
    downloads: DownloadService
    hotkeys: GlobalHotkeyService
    source: YtDlpSource


def build_context(paths: Paths, settings: Settings) -> AppContext:
    paths.ensure()
    bus = EventBus()
    runner = TaskRunner(max_workers=3)
    theme = Theme(str(settings.get("app", "theme")), float(settings.get("app", "ui_scale")))

    source = YtDlpSource(
        cache_dir=paths.cache_dir / "ytdlp",
        quality=str(settings.get("playback", "stream_quality")),
        cookies_file=paths.cookies_file,
        send_cookies=bool(settings.get("youtube", "send_cookies_to_player")),
    )

    search = SearchService(
        provider=source,
        runner=runner,
        bus=bus,
        cache=TtlCache(JsonStore(paths.cache_dir / "search.json")),
        limit=int(settings.get("youtube", "search_results")),
    )

    history = HistoryService(HistoryStore(JsonStore(paths.history_file)), bus)

    playlists = PlaylistService(
        PlaylistStore(JsonStore(paths.playlists_file)),
        bus,
    )

    def engine_factory(on_event: Callable[[str, object], None], surface: int | None) -> MpvAudioEngine:
        return MpvAudioEngine(
            exe=paths.mpv_path(),
            volume=int(settings.get("playback", "volume")),
            on_event=on_event,
            log_file=paths.logs_dir / "mpv.log",
            surface=surface,
        )

    playback = PlaybackService(
        engine_factory=engine_factory,
        resolver=SourceRouter({"radio": RadioStreamResolver()}, source),
        runner=runner,
        bus=bus,
        history=history,
        cache=TtlCache(JsonStore(paths.cache_dir / "streams.json")),
        volume=int(settings.get("playback", "volume")),
        seek_seconds=int(settings.get("playback", "seek_seconds")),
        autoplay_next=bool(settings.get("playback", "autoplay_next")),
    )

    # Downloads are long: they get their own pool so searching or starting a
    # track stays instant while a video is being saved. Radio recordings are
    # indexed in the same store, which is what makes them appear in Local.
    downloads = DownloadService(
        downloader=YtDlpDownloader(
            downloads_dir=paths.downloads_dir,
            ffmpeg_path=paths.ffmpeg_path(),
        ),
        store=LocalMediaStore(JsonStore(paths.downloads_file)),
        runner=TaskRunner(max_workers=2, name="diora-downloads"),
        bus=bus,
    )

    radio = RadioService(
        provider=RadioBrowserClient(),
        store=RadioFavoritesStore(JsonStore(paths.radio_favorites_file)),
        cache=TtlCache(JsonStore(paths.cache_dir / "radio.json")),
        runner=runner,
        bus=bus,
        playback=playback,
        recordings_dir=paths.recordings_dir,
        downloads=downloads,
    )

    account = AccountService(
        repo=FileAccountRepository(paths.account_file, paths.cookies_file),
        bus=bus,
        runner=runner,
    )

    feed = FeedService(
        provider=InnertubeClient(cookies_file=paths.cookies_file),
        runner=runner,
        bus=bus,
        cache=TtlCache(JsonStore(paths.cache_dir / "feed.json")),
        is_connected=lambda: account.info.connected,
    )

    # Thumbnails get their own small pool: fifty covers must not queue in front
    # of a search or a stream resolution on the shared runner.
    thumbnails = ThumbnailService(
        cache_dir=paths.cache_dir,
        bus=bus,
        runner=TaskRunner(max_workers=3, name="diora-thumbs"),
        enabled=bool(settings.get("app", "show_thumbnails")),
    )

    # The global shortcut is registered by the window (after the UI can show a
    # message); the service only owns the listener.
    hotkeys = GlobalHotkeyService(WindowsGlobalHotkey(), bus)

    return AppContext(
        paths=paths,
        settings=settings,
        theme=theme,
        bus=bus,
        runner=runner,
        search=search,
        playback=playback,
        radio=radio,
        account=account,
        history=history,
        playlists=playlists,
        feed=feed,
        thumbnails=thumbnails,
        downloads=downloads,
        hotkeys=hotkeys,
        source=source,
    )


def update_ytdlp(paths: Paths) -> str:
    """Upgrade yt-dlp in the uv environment (source installs only).

    A frozen build bundles its own copy of yt-dlp, so this cannot work there;
    the caller checks ``frozen`` before offering the action.
    """
    uv = shutil.which("uv")
    if uv is None:
        raise RuntimeError("uv est introuvable dans le PATH.")
    completed = subprocess.run(  # noqa: S603 - fixed command, local tool
        [uv, "sync", "--upgrade-package", "yt-dlp"],
        cwd=str(paths.root),
        capture_output=True,
        text=True,
        timeout=300,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or "La mise à jour a échoué.").strip()[-400:])
    return installed_version()


def is_frozen() -> bool:
    import sys

    return bool(getattr(sys, "frozen", False))


def app_icon_path(paths: Paths) -> Path | None:
    icon = paths.app_icon
    return icon if icon.is_file() else None


def open_in_explorer(path: Path) -> None:
    try:
        os.startfile(str(path))  # noqa: S606 - Windows-only desktop app
    except OSError:
        logging.getLogger(__name__).warning("Cannot open %s", path)
