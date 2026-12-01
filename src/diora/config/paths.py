"""Where Diora keeps its files.

Everything lives inside the project folder, never in %APPDATA%: the dev run and
the packaged build share the same ``data/`` directory, as requested.

Resolution order for the data folder:
1. ``DIORA_DATA_DIR`` (set by dev.bat and deploy.bat);
2. packaged build: the first existing ``data`` folder next to the exe, then
   one or two levels above it (``dist/Diora/Diora.exe`` -> ``<root>/data``);
3. source run: the project root found by walking up to ``pyproject.toml``.
"""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


def _resolve_root() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        for candidate in (exe_dir, exe_dir.parent, exe_dir.parent.parent):
            if (candidate / "data").is_dir():
                return candidate
        return exe_dir
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    return here.parents[3]


def _bundle_dir() -> Path | None:
    """Directory of the files bundled by PyInstaller, if any."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return None


def project_root() -> Path:
    """Project folder, resolved without reading the environment."""
    return _resolve_root()


@dataclass(frozen=True)
class Paths:
    root: Path
    data: Path
    bin: Path
    assets: Path

    # --- data sub-folders -------------------------------------------------
    @property
    def settings_file(self) -> Path:
        return self.data / "settings.toml"

    @property
    def logs_dir(self) -> Path:
        return self.data / "logs"

    @property
    def cache_dir(self) -> Path:
        return self.data / "cache"

    @property
    def library_dir(self) -> Path:
        return self.data / "library"

    @property
    def account_dir(self) -> Path:
        return self.data / "account"

    @property
    def cookies_file(self) -> Path:
        return self.account_dir / "cookies.txt"

    @property
    def account_file(self) -> Path:
        return self.account_dir / "account.json"

    @property
    def history_file(self) -> Path:
        return self.library_dir / "history.json"

    @property
    def playlists_file(self) -> Path:
        return self.library_dir / "playlists.json"

    @property
    def radio_favorites_file(self) -> Path:
        return self.library_dir / "radio_favorites.json"

    @property
    def recordings_dir(self) -> Path:
        return self.data / "recordings"

    @property
    def downloads_dir(self) -> Path:
        return self.data / "downloads"

    @property
    def downloads_file(self) -> Path:
        return self.library_dir / "downloads.json"

    @property
    def app_icon(self) -> Path:
        return self.assets / "icon.ico"

    @property
    def env_file(self) -> Path:
        return self.root / ".env"

    def mpv_path(self) -> Path:
        override = os.environ.get("DIORA_MPV_PATH", "").strip()
        if override:
            return Path(override).expanduser()
        return self.bin / "mpv.exe"

    def ffmpeg_path(self) -> Path | None:
        """Bundled ffmpeg first, then one installed on the system."""
        override = os.environ.get("DIORA_FFMPEG_PATH", "").strip()
        if override:
            return Path(override).expanduser()
        candidate = self.bin / "ffmpeg.exe"
        if candidate.is_file():
            return candidate
        found = shutil.which("ffmpeg")
        return Path(found) if found else None

    def ensure(self) -> None:
        for folder in (
            self.data,
            self.logs_dir,
            self.cache_dir,
            self.library_dir,
            self.account_dir,
            self.recordings_dir,
            self.downloads_dir,
        ):
            folder.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_paths() -> Paths:
    root = _resolve_root()
    override = os.environ.get("DIORA_DATA_DIR", "").strip()
    data = Path(override).expanduser() if override else root / "data"
    bundle = _bundle_dir()
    bin_dir = (bundle / "bin") if bundle else (root / "bin")
    assets_dir = (bundle / "assets") if bundle else (root / "assets")
    return Paths(root=root, data=data, bin=bin_dir, assets=assets_dir)


def reset_paths_cache() -> None:
    """Used by tests after changing the environment."""
    get_paths.cache_clear()
